"""维基百科地震列表解析的共享工具（国内/海外入口共用）。"""

from __future__ import annotations

import io
import os
import re
import time
from typing import Any
from urllib.parse import quote

import pandas as pd
import requests

REQUEST_TIMEOUT = 40
WIKI_PAGE = "https://en.wikipedia.org/wiki/"
_USER_AGENT = "EQ-Agent/1.0 (research; +https://example.local)"


def norm_token(s: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", str(s).lower())


def flatten_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if isinstance(out.columns, pd.MultiIndex):
        out.columns = [
            "_".join(
                str(p).strip()
                for p in tup
                if str(p).strip().lower() not in ("nan", "none")
            )
            for tup in out.columns
        ]
    return out


def col_match(columns: list[str], candidates: list[str]) -> str | None:
    flat = {norm_token(c): c for c in columns}
    for cand in candidates:
        n = norm_token(cand)
        for nk, orig in flat.items():
            if n in nk or nk in n:
                return orig
    return None


def pick_columns(df: pd.DataFrame) -> dict[str, str] | None:
    cols = [str(c) for c in df.columns]
    mag_c = col_match(
        cols,
        [
            "magnitude",
            "mag",
            "mw",
            "ml",
            "ms",
            "moment magnitude",
            "richter",
            "magnitude (mw)",
        ],
    )
    loc_c = col_match(
        cols,
        ["location", "epicenter", "place", "region", "area", "prefecture"],
    )
    death_c = col_match(
        cols, ["deaths", "fatalities", "death", "killed", "casualties"]
    )
    notes_c = col_match(
        cols,
        [
            "notes",
            "damage",
            "comments",
            "description",
            "secondary effects",
            "secondaryeffects",
            "impact",
            "effects",
        ],
    )
    date_c = col_match(cols, ["date", "time", "year"])
    if mag_c is None:
        return None
    return {
        "mag": mag_c,
        "location": loc_c or "",
        "deaths": death_c or "",
        "notes": notes_c or "",
        "date": date_c or "",
    }


def parse_magnitude(val: Any) -> float | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    s = str(val).strip()
    m = re.search(r"(\d+(?:\.\d+)?)", s)
    if not m:
        return None
    try:
        return float(m.group(1))
    except ValueError:
        return None


def parse_deaths_label(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return "Unknown"
    s = str(val).strip()
    if not s or s.lower() in {"nan", "none", "unknown", "？", "?"}:
        return "Unknown"
    if s in {"0", "–", "-", "—", "None"}:
        return "0"
    if re.fullmatch(r"\d+", s):
        return s
    m = re.search(r"(\d+)", s)
    return m.group(1) if m else "Unknown"


def merge_usable_tables(dfs: list[pd.DataFrame]) -> pd.DataFrame:
    pieces: list[pd.DataFrame] = []
    for raw in dfs:
        df = flatten_columns(raw)
        mapping = pick_columns(df)
        if not mapping:
            continue
        slim = pd.DataFrame(
            {
                "date": df[mapping["date"]] if mapping["date"] else None,
                "location": df[mapping["location"]] if mapping["location"] else "",
                "magnitude_raw": df[mapping["mag"]],
                "deaths_raw": df[mapping["deaths"]] if mapping["deaths"] else None,
                "notes_raw": df[mapping["notes"]] if mapping["notes"] else "",
            }
        )
        slim["magnitude"] = slim["magnitude_raw"].map(parse_magnitude)
        slim = slim.dropna(subset=["magnitude"])
        pieces.append(slim)
    if not pieces:
        return pd.DataFrame(
            columns=["date", "location", "magnitude", "deaths_label", "notes_raw"]
        )
    merged = pd.concat(pieces, ignore_index=True)
    merged["deaths_label"] = merged["deaths_raw"].map(parse_deaths_label)
    merged["location"] = merged["location"].fillna("").astype(str)
    merged["notes_raw"] = merged["notes_raw"].fillna("").astype(str)
    return merged


def _env_int(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return max(1, int(raw))
    except ValueError:
        return default


def wiki_get_with_retries(
    url: str,
    *,
    params: dict | None = None,
    timeout: int = REQUEST_TIMEOUT,
) -> requests.Response:
    """带重试的维基请求；可用 EQ_WIKI_TIMEOUT_S / EQ_WIKI_RETRIES 控制超时与重试。"""
    headers = {"User-Agent": _USER_AGENT}
    env_timeout = _env_int("EQ_WIKI_TIMEOUT_S", timeout)
    effective_timeout = min(timeout, env_timeout)
    retries = _env_int("EQ_WIKI_RETRIES", 3)
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, timeout=effective_timeout, headers=headers)
            r.raise_for_status()
            return r
        except (requests.RequestException,) as e:
            last_err = e
            if attempt >= retries - 1:
                raise
            time.sleep(1.5 * (2**attempt))
    assert last_err is not None
    raise last_err


def title_to_url(title: str) -> str:
    # Wikipedia 标题通常用空格；URL 需要下划线/转义
    return WIKI_PAGE + quote(title.replace(" ", "_"))


def load_tables_from_html(html: str) -> list[pd.DataFrame]:
    return pd.read_html(io.StringIO(html), flavor="lxml")


def load_tables_from_page(title: str) -> list[pd.DataFrame]:
    r = wiki_get_with_retries(title_to_url(title))
    return load_tables_from_html(r.text)


def llm_summarize_notes(notes: list[str], *, context: str, magnitude: float) -> str:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    base_url = (os.getenv("OPENAI_API_BASE") or "").strip().rstrip("/")
    model = (os.getenv("OPENAI_MODEL_NAME") or "glm-4-flash").strip()
    if not api_key or not base_url:
        return ""

    from openai import OpenAI

    bullets = "\n".join(f"- {t[:500]}" for t in notes if str(t).strip())[:8000]
    prompt = (
        f"以下为{context}、震级约 {magnitude} 的历史地震 Notes 片段。\n"
        "请用中文列出与**倒塌房屋、海啸、滑坡、伤亡比例、基础设施破坏**相关的要点（每条不超过25字），"
        "不要杜撰数字；若无信息写「无补充」。\n\n"
        f"{bullets}"
    )
    client = OpenAI(api_key=api_key, base_url=base_url)
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=512,
    )
    return (resp.choices[0].message.content or "").strip()
