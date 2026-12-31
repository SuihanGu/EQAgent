"""从 GEM global_exposure_model 自动下载并提取国家 CSV（可选增强）。

为什么需要：
- 用户只提供国家/地区关键词时，希望自动定位 GEM Release 资产并下载
- 下载后缓存到 data/ 下，供 get_gem_building_data 直接读取

限制：
- 依赖外网访问 GitHub（api.github.com / github.com）。若环境 SSL/代理受限，会失败并返回可解释错误。
"""

from __future__ import annotations

import json
import os
import re
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import pandas as pd
import requests
from geopy.distance import geodesic


GITHUB_API = "https://api.github.com"
REPO = "gem/global_exposure_model"
REQUEST_TIMEOUT = 60


@dataclass(frozen=True)
class GemFetchConfig:
    tag: str
    country: str
    out_dir: Path
    cache_dir: Path


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _default_tag() -> str:
    # GitHub tag_name 通常是 `2023.1.1`（不带 v），而 release 标题常写成 `v2023.1.1`。
    # 这里默认对齐 GEM 官方 release tag。
    return (os.getenv("EQ_GEM_TAG") or "2023.1.1").strip()


def _normalize_github_release_tag(tag: str) -> str:
    """把用户输入的 `v2023.1.1` 规范化为 GitHub API 的 tag_name `2023.1.1`（若适用）。"""
    t = (tag or "").strip()
    if re.fullmatch(r"v\d+(\.\d+)*", t):
        return t[1:]
    return t


def _resolve_release_dict(requested_tag: str) -> tuple[dict[str, Any], str]:
    """返回 (release_json, resolved_tag)。会在 404 时尝试去掉前缀 `v` 的备用 tag。"""
    candidates: list[str] = []
    t0 = requested_tag.strip()
    if t0:
        candidates.append(t0)
        t1 = _normalize_github_release_tag(t0)
        if t1 not in candidates:
            candidates.append(t1)
        # 若用户给的是无 v 版本，也尝试补一个 v（少数仓库可能存在）
        if not t0.startswith("v"):
            candidates.append(f"v{t0}")

    last_err: Exception | None = None
    for t in candidates:
        try:
            rel = _github_get(f"{GITHUB_API}/repos/{REPO}/releases/tags/{t}")
            return rel, t
        except Exception as e:
            last_err = e
            continue
    raise last_err or RuntimeError("无法解析 GEM release tag")


def _default_dirs() -> tuple[Path, Path]:
    root = _project_root()
    out_dir = root / "data" / "gem_exposure"
    cache_dir = root / "data" / "gem_cache"
    return out_dir, cache_dir


def _sanitize_country(country: str) -> str:
    c = (country or "").strip()
    c = re.sub(r"[^\w\- ]+", "_", c)
    return c.strip().replace(" ", "_")


def _github_get(url: str) -> dict[str, Any]:
    headers = {
        "User-Agent": "EQ-Agent/1.0 (research; +https://example.local)",
        "Accept": "application/vnd.github+json",
    }
    token = (os.getenv("GITHUB_TOKEN") or "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    retries = int((os.getenv("EQ_GEM_GITHUB_RETRIES") or "4").strip() or "4")
    retries = max(0, min(retries, 8))
    backoff = float((os.getenv("EQ_GEM_GITHUB_BACKOFF_S") or "1.0").strip() or "1.0")
    backoff = max(0.0, min(backoff, 10.0))

    last_err = None
    for attempt in range(retries + 1):
        try:
            r = requests.get(url, timeout=REQUEST_TIMEOUT, headers=headers)
            r.raise_for_status()
            return r.json()
        except (requests.exceptions.SSLError, requests.exceptions.ConnectionError) as e:
            last_err = e
            if attempt < retries and backoff:
                time.sleep(backoff * (attempt + 1))
        except Exception as e:
            # 其他错误不重试（如 403/404）
            raise e
    raise last_err or RuntimeError("GitHub API 请求失败（未知原因）")


def _pick_zip_asset(release: dict[str, Any]) -> dict[str, Any] | None:
    assets = release.get("assets") or []
    # 常见是 source code zipball；优先选“Source code (zip)”
    for a in assets:
        name = str(a.get("name") or "")
        if name.lower().endswith(".zip"):
            return a
    return None


def _download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": "EQ-Agent/1.0 (research; +https://example.local)"}
    token = (os.getenv("GITHUB_TOKEN") or "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    retries = int((os.getenv("EQ_GEM_DOWNLOAD_RETRIES") or "2").strip() or "2")
    retries = max(0, min(retries, 6))
    backoff = float((os.getenv("EQ_GEM_DOWNLOAD_BACKOFF_S") or "1.0").strip() or "1.0")
    backoff = max(0.0, min(backoff, 10.0))

    last_err = None
    for attempt in range(retries + 1):
        try:
            with requests.get(url, stream=True, timeout=REQUEST_TIMEOUT, headers=headers) as r:
                r.raise_for_status()
                with dest.open("wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            f.write(chunk)
            return
        except (requests.exceptions.SSLError, requests.exceptions.ConnectionError) as e:
            last_err = e
            if attempt < retries and backoff:
                time.sleep(backoff * (attempt + 1))
        except Exception as e:
            raise e
    raise last_err or RuntimeError("下载失败（未知原因）")


def _iter_zip_csv_candidates(z: zipfile.ZipFile, country: str) -> Iterable[str]:
    # country 目录名可能是 Japan 或 Japan_...，这里用包含匹配
    c = _sanitize_country(country).lower()
    for info in z.infolist():
        name = info.filename
        if not name.lower().endswith(".csv"):
            continue
        # 只看路径里包含国家名片段
        if f"/{c}/" in name.lower() or name.lower().endswith(f"/{c}.csv"):
            yield name


def _csv_has_required_columns(df: pd.DataFrame) -> bool:
    cols = {str(c).strip().upper() for c in df.columns}
    return {"LATITUDE", "LONGITUDE", "TAXONOMY"}.issubset(cols)


def _pick_best_csv(
    z: zipfile.ZipFile,
    candidates: list[str],
    *,
    epicenter_lat: float | None = None,
    epicenter_lon: float | None = None,
) -> str | None:
    """挑选最合适的国家 CSV。

    优先：含 LATITUDE/LONGITUDE/TAXONOMY 且可读；若提供震中，则优先选“样本点更接近震中”的文件。
    回退：若无坐标列，则返回第一个可读 CSV（交由 get_gem_building_data 走汇总模式）。
    """
    scored: list[tuple[float, int, str]] = []
    readable_any: list[str] = []

    for name in candidates:
        try:
            with z.open(name) as f:
                df = pd.read_csv(f, nrows=200)
            if df is None or df.empty:
                continue
            readable_any.append(name)
            cols = {str(c).strip().upper() for c in df.columns}
            if not {"TAXONOMY"}.issubset(cols):
                continue

            if {"LATITUDE", "LONGITUDE"}.issubset(cols):
                sub = df.copy()
                sub["LATITUDE"] = pd.to_numeric(sub["LATITUDE"], errors="coerce")
                sub["LONGITUDE"] = pd.to_numeric(sub["LONGITUDE"], errors="coerce")
                sub = sub.dropna(subset=["LATITUDE", "LONGITUDE"])
                if sub.empty:
                    continue

                if epicenter_lat is not None and epicenter_lon is not None:
                    ep = (float(epicenter_lat), float(epicenter_lon))
                    dists = []
                    for _, r in sub.iterrows():
                        try:
                            dists.append(geodesic(ep, (float(r["LATITUDE"]), float(r["LONGITUDE"]))).km)
                        except Exception:
                            continue
                    score_dist = float(min(dists)) if dists else 1e9
                else:
                    score_dist = 0.0

                # 文件名偏好：exposure / adm1 往往更细
                low = name.lower()
                pref = 0
                if "exposure" in low:
                    pref -= 2
                if "adm1" in low:
                    pref -= 1
                scored.append((score_dist, pref, name))
        except Exception:
            continue

    if scored:
        scored.sort(key=lambda x: (x[0], x[1], x[2]))
        return scored[0][2]

    # 回退：没有坐标列时，仍返回一个可读 CSV（例如 Exposure_Summary_Taxonomy）
    return readable_any[0] if readable_any else None


def fetch_gem_country_csv(
    *,
    country: str,
    tag: str | None = None,
    epicenter_lat: float | None = None,
    epicenter_lon: float | None = None,
    out_dir: str | Path | None = None,
    cache_dir: str | Path | None = None,
) -> dict[str, Any]:
    """下载指定 tag 的 GEM Release zip，并提取该国家的一个“可用 exposure CSV”。

    返回：
    - ok: bool
    - extracted_csv: str（本地路径）
    - source_zip: str（缓存 zip 路径）
    - zip_member: str（zip 内文件路径）
    - error: str（失败时）
    """
    t = (tag or _default_tag()).strip()
    if not t:
        return {"ok": False, "error": "tag 为空（例如 2023.1.1 或 v2023.1.1）"}
    if not (country or "").strip():
        return {"ok": False, "error": "country 为空（例如 Japan）"}

    default_out, default_cache = _default_dirs()
    outp = Path(out_dir) if out_dir is not None else default_out
    cachep = Path(cache_dir) if cache_dir is not None else default_cache

    cfg = GemFetchConfig(tag=t, country=country.strip(), out_dir=outp, cache_dir=cachep)
    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    cfg.cache_dir.mkdir(parents=True, exist_ok=True)

    # 可选：用户手动指定 zip 直链，绕开 GitHub API
    direct_zip_url = (os.getenv("EQ_GEM_ZIP_URL") or "").strip()

    # 1) 获取 release 信息（或使用直链）
    release = None
    resolved_tag = cfg.tag
    if not direct_zip_url:
        try:
            release, resolved_tag = _resolve_release_dict(cfg.tag)
        except Exception as e:
            return {"ok": False, "error": f"GitHub release 查询失败：{type(e).__name__}: {e}"}

    zip_url = direct_zip_url
    if not zip_url:
        asset = _pick_zip_asset(release or {})
        if asset and asset.get("browser_download_url"):
            zip_url = str(asset["browser_download_url"])
        else:
            # fallback：用 zipball_url
            zip_url = str((release or {}).get("zipball_url") or "").strip()
    if not zip_url:
        return {"ok": False, "error": f"未找到 tag={cfg.tag} 的 zip 下载链接"}

    # 2) 下载缓存 zip
    # 缓存文件名用 resolved_tag，避免 `v2023.1.1` 与 `2023.1.1` 重复下载两份
    zip_path = cfg.cache_dir / f"{resolved_tag}.zip"
    try:
        if not zip_path.is_file() or zip_path.stat().st_size < 1024 * 1024:
            _download_file(zip_url, zip_path)
    except Exception as e:
        return {"ok": False, "error": f"下载 GEM zip 失败：{type(e).__name__}: {e}", "zip_url": zip_url}

    # 3) 在 zip 中定位国家 CSV 并提取
    try:
        with zipfile.ZipFile(zip_path, "r") as z:
            cands = list(_iter_zip_csv_candidates(z, cfg.country))
            if not cands:
                return {
                    "ok": False,
                    "error": f"zip 内未找到包含国家目录名的 CSV：{cfg.country}",
                    "source_zip": str(zip_path),
                }
            picked = _pick_best_csv(
                z,
                cands,
                epicenter_lat=epicenter_lat,
                epicenter_lon=epicenter_lon,
            )
            if not picked:
                return {
                    "ok": False,
                    "error": f"找到 {len(cands)} 个候选 CSV，但无法选择可读文件",
                    "source_zip": str(zip_path),
                    "candidates_sample": cands[:20],
                }

            out_country_dir = cfg.out_dir / _sanitize_country(cfg.country)
            out_country_dir.mkdir(parents=True, exist_ok=True)
            out_csv = out_country_dir / Path(picked).name
            with z.open(picked) as src, out_csv.open("wb") as dst:
                dst.write(src.read())

        return {
            "ok": True,
            "extracted_csv": str(out_csv),
            "source_zip": str(zip_path),
            "zip_member": picked,
            "tag_requested": cfg.tag,
            "tag_resolved": resolved_tag,
            "country": cfg.country,
        }
    except Exception as e:
        return {"ok": False, "error": f"解压/提取失败：{type(e).__name__}: {e}", "source_zip": str(zip_path)}

