"""本地 USGS ComCat 历史地震目录加载器 + 历史锚点匹配器。

用途：替代海外历史模块对 en.wikipedia.org 的抓取（后者常超时/连接重置）。
数据源：data/usgs_comcat_m5_1900_2026.csv（USGS ANSS ComCat FDSN，M>=5.0，1900—2026）。

匹配逻辑与维基路径一致：震级 ± mag_tolerance → 国家/地点字面匹配 → 按震级差排序 → 最多 max_cases 条。
"""
from __future__ import annotations

import math
import os
from pathlib import Path
from typing import Any

import pandas as pd

_ROOT = Path(__file__).resolve().parents[1]
_DEFAULT_CSV = _ROOT / "data" / "usgs_comcat_m5_1900_2026.csv"


def _load_catalog(csv_path: str | Path | None = None) -> pd.DataFrame:
    p = Path(csv_path) if csv_path else Path(os.getenv("EQ_COMCAT_CSV", str(_DEFAULT_CSV)))
    if not p.is_file():
        return pd.DataFrame(columns=["time", "latitude", "longitude", "depth", "mag", "magType", "place", "id"])
    df = pd.read_csv(p)
    for col in ["latitude", "longitude", "depth", "mag"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def _match_token(text: str, hint: str) -> bool:
    import re
    t = (text or "").lower()
    h = (hint or "").strip().lower()
    if not h:
        return True
    for part in re.split(r"[\s,，]+", h):
        part = part.strip()
        if part and re.search(rf"\b{re.escape(part)}\b", t):
            return True
    return False


def get_catalog_history_impact(
    location: str,
    magnitude: float,
    *,
    country_hint: str = "",
    mag_tolerance: float = 0.5,
    max_cases: int = 8,
    use_llm_notes: bool = True,
) -> dict[str, Any]:
    """从本地 ComCat 目录提取历史锚点，返回结构与 get_wiki_history_impact_global 对齐。"""
    df = _load_catalog()
    if df.empty:
        return {
            "ok": False,
            "error": "本地 ComCat 历史目录不存在（data/usgs_comcat_m5_1900_2026.csv）。",
            "text": "",
            "rows": [],
            "source_title": None,
            "scope": None,
        }

    lo, hi = magnitude - mag_tolerance, magnitude + mag_tolerance
    sub = df[(df["mag"] >= lo) & (df["mag"] <= hi)].copy()
    if sub.empty:
        return {
            "ok": True,
            "scope": "no_magnitude_match",
            "source_title": "USGS ComCat (local)",
            "text": f"数据源：USGS ComCat（本地缓存）\n未找到震级在 {lo:.1f}–{hi:.1f} 范围内的历史记录。",
            "rows": [],
            "llm_notes": None,
        }

    hint = (country_hint or "").strip() or (location or "").strip()
    place_text = sub["place"].fillna("").astype(str)
    mask = place_text.map(lambda x: _match_token(x, hint))
    if mask.any():
        sub = sub[mask]
        scope = "country_matched" if country_hint else "location_matched"
    else:
        scope = "magnitude_only"

    sub = sub.assign(_dm=(sub["mag"] - float(magnitude)).abs()).sort_values(["_dm", "time"], ascending=[True, False]).drop(columns="_dm")
    top = sub.head(max_cases)

    rows_out: list[dict[str, Any]] = []
    for _, r in top.iterrows():
        t = str(r.get("time", ""))[:19].replace("T", " ")
        place = str(r.get("place", ""))
        depth = r.get("depth")
        depth_s = f"{depth:g}km" if pd.notna(depth) else "—"
        rows_out.append(
            {
                "date": t,
                "magnitude": float(r["mag"]),
                "deaths": "—",
                "location": place,
                "notes_excerpt": f"{r.get('magType', '')} · 深度 {depth_s}",
            }
        )

    lines = [f"{it['date']} | M{it['magnitude']} | {it['location'][:80]}" for it in rows_out]
    text = f"数据源：USGS ComCat（本地缓存）\n范围模式：{scope}\n" + "\n".join(lines)
    return {
        "ok": True,
        "scope": scope,
        "source_title": "USGS ComCat (local)",
        "text": text,
        "rows": rows_out,
        "llm_notes": None,
    }
