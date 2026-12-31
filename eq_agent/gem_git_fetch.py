"""通过 git 仓库拉取 GEM exposure CSV（不依赖 GitHub API / Releases）。

使用场景：
- GitHub API 受限/间歇 SSL 失败时，直接 clone 仓库并读取其中的 CSV
- 仓库体积很大，因此默认用 sparse-checkout 只拉取某个国家目录

依赖：
- 系统已安装 git，并且可在 PATH 中调用
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any


DEFAULT_REPO_URL = "https://github.com/gem/global_exposure_model.git"


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _sanitize_country(country: str) -> str:
    c = (country or "").strip()
    c = re.sub(r"[^\w\- ]+", "_", c)
    return c.strip().replace(" ", "_")


def _run_git(args: list[str], *, cwd: Path) -> tuple[int, str]:
    p = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out = (p.stdout or "") + ("\n" + p.stderr if p.stderr else "")
    return p.returncode, out.strip()


def fetch_gem_country_csv_via_git(
    *,
    country: str,
    region_hint: str = "East_Asia",
    repo_url: str = DEFAULT_REPO_URL,
    ref: str = "main",
    dest_dir: str | Path | None = None,
) -> dict[str, Any]:
    """用 sparse-checkout 拉取某国家目录，并返回一个 CSV 路径。

    约定目录结构（仓库内）：
    - <Region>/<Country>/**/*.csv

    返回：
    - ok: bool
    - repo_dir: str
    - csv_candidates: list[str]
    - extracted_csv: str（挑选的一个 CSV）
    - error: str
    """
    if not (country or "").strip():
        return {"ok": False, "error": "country 为空（例如 Japan）"}

    root = _project_root()
    base = Path(dest_dir) if dest_dir is not None else (root / "data" / "gem_repo_cache")
    base.mkdir(parents=True, exist_ok=True)

    c = _sanitize_country(country)
    repo_dir = base / f"global_exposure_model__{c}"

    # 目标 sparse 路径：优先 region_hint/country；不确定时用户可改 region_hint
    sparse_path = f"{region_hint.strip().rstrip('/')}/{c}"

    # 初始化/更新仓库
    if not (repo_dir / ".git").is_dir():
        repo_dir.mkdir(parents=True, exist_ok=True)
        code, out = _run_git(["clone", "--filter=blob:none", "--no-checkout", repo_url, str(repo_dir)], cwd=base)
        if code != 0:
            return {"ok": False, "error": f"git clone 失败：{out}"}

    # 设置 sparse-checkout
    code, out = _run_git(["sparse-checkout", "init", "--cone"], cwd=repo_dir)
    if code != 0:
        return {"ok": False, "error": f"git sparse-checkout init 失败：{out}", "repo_dir": str(repo_dir)}

    code, out = _run_git(["sparse-checkout", "set", sparse_path], cwd=repo_dir)
    if code != 0:
        return {"ok": False, "error": f"git sparse-checkout set 失败：{out}", "repo_dir": str(repo_dir)}

    # 拉取并 checkout 指定 ref
    code, out = _run_git(["fetch", "--depth", "1", "origin", ref], cwd=repo_dir)
    if code != 0:
        return {"ok": False, "error": f"git fetch 失败：{out}", "repo_dir": str(repo_dir)}

    code, out = _run_git(["checkout", "FETCH_HEAD"], cwd=repo_dir)
    if code != 0:
        return {"ok": False, "error": f"git checkout 失败：{out}", "repo_dir": str(repo_dir)}

    # 搜索 CSV（只在 sparse path 内）
    target_dir = repo_dir / sparse_path
    if not target_dir.exists():
        return {
            "ok": False,
            "error": f"未找到目录：{target_dir}（可能 region_hint 不对）",
            "repo_dir": str(repo_dir),
            "sparse_path": sparse_path,
        }

    csvs = sorted([str(p) for p in target_dir.rglob("*.csv")])
    if not csvs:
        return {
            "ok": False,
            "error": f"目录内未找到 CSV：{target_dir}",
            "repo_dir": str(repo_dir),
            "sparse_path": sparse_path,
        }

    # 先返回一个“最可能”的：文件名包含 exposure 或 adm1 的优先
    def _score(path: str) -> tuple[int, int]:
        low = path.lower()
        a = 0 if "exposure" in low else 1
        b = 0 if "adm1" in low else 1
        return (a, b)

    csvs.sort(key=_score)
    return {
        "ok": True,
        "repo_dir": str(repo_dir),
        "sparse_path": sparse_path,
        "csv_candidates": csvs[:50],
        "extracted_csv": csvs[0],
        "country": country,
        "region_hint": region_hint,
        "ref": ref,
        "repo_url": repo_url,
    }

