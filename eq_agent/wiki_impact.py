"""维基百科「中国地震列表」历史影响提取（含本地 CSV 兜底与 LLM 摘要）。"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pandas as pd

from eq_agent.geo_aliases import PROVINCE_ALIASES, province_keywords
from eq_agent.wiki_common import (
    WIKI_PAGE,
    col_match as _col_match,
    flatten_columns as _flatten_columns,
    llm_summarize_notes as _llm_summarize_notes_common,
    load_tables_from_html,
    merge_usable_tables as _merge_usable_tables,
    norm_token as _norm_token,
    parse_deaths_label as _parse_deaths_label,
    parse_magnitude as _parse_magnitude,
    pick_columns as _pick_columns,
    wiki_get_with_retries,
)

WIKI_URL = WIKI_PAGE + "List_of_earthquakes_in_China"
REQUEST_TIMEOUT = 40


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _fallback_csv_path() -> Path:
    env = os.getenv("EQ_WIKI_FALLBACK_CSV", "").strip()
    if env:
        return Path(env)
    return _project_root() / "data" / "wiki_china_earthquakes_fallback.csv"


def _china_local_csv_path() -> Path:
    env = os.getenv("EQ_CHINA_EARTHQUAKES_CSV", "").strip()
    if env:
        return Path(env)
    return _project_root() / "data" / "china_earthquakes_local.csv"


def _location_keywords(location_hint: str) -> list[str]:
    return province_keywords(location_hint)


def _row_matches_location(text: str, location_hint: str) -> bool:
    t = (text or "").lower()
    t_norm = _norm_token(text or "")
    for kw in _location_keywords(location_hint):
        if not kw:
            continue
        if kw.lower() in t:
            return True
        kn = _norm_token(kw)
        if kn and kn in t_norm:
            return True
    return False


def _load_tables_from_web() -> list[pd.DataFrame]:
    r = wiki_get_with_retries(WIKI_URL, timeout=REQUEST_TIMEOUT)
    return load_tables_from_html(r.text)


def _load_tables_cached() -> list[pd.DataFrame]:
    try:
        return _load_tables_from_web()
    except Exception:
        path = _fallback_csv_path()
        if not path.is_file():
            raise FileNotFoundError(
                f"维基抓取失败且未找到兜底文件：{path}。请设置 EQ_WIKI_FALLBACK_CSV 或运行 scripts/snapshot_wiki_table.py。"
            ) from None
        df = pd.read_csv(path)
        return [df]


def _filter_events(
    df: pd.DataFrame, location: str, magnitude: float, mag_tol: float
) -> tuple[pd.DataFrame, str]:
    lo, hi = magnitude - mag_tol, magnitude + mag_tol
    sub = df[(df["magnitude"] >= lo) & (df["magnitude"] <= hi)].copy()
    if not location.strip():
        return sub, "china_wide"

    loc_mask = sub["location"].str.cat(
        [sub.get("notes_raw", pd.Series("", index=sub.index)).astype(str)],
        sep=" ",
    ).map(lambda x: _row_matches_location(x, location))
    prov = sub[loc_mask]
    if not prov.empty:
        return prov, "province"
    # 国内通用：省内无锚点时禁止静默回退全国高死亡震例
    return sub.iloc[0:0].copy(), "province_empty"


def _load_china_local_table() -> pd.DataFrame:
    path = _china_local_csv_path()
    if not path.is_file():
        return pd.DataFrame(
            columns=["date", "location", "magnitude", "deaths_label", "notes_raw"]
        )
    raw = pd.read_csv(path)
    slim = pd.DataFrame(
        {
            "date": raw.get("Date", raw.get("date", "")),
            "location": raw.get("Location", raw.get("location", "")).astype(str),
            "magnitude_raw": raw.get("Magnitude", raw.get("magnitude", "")),
            "deaths_raw": raw.get("Deaths", raw.get("deaths", "")),
            "notes_raw": raw.get("Notes", raw.get("notes", "")).astype(str),
        }
    )
    slim["magnitude"] = slim["magnitude_raw"].map(_parse_magnitude)
    slim = slim.dropna(subset=["magnitude"])
    slim["deaths_label"] = slim["deaths_raw"].map(_parse_deaths_label)
    return slim


def _merge_wiki_and_local(merged: pd.DataFrame) -> pd.DataFrame:
    local = _load_china_local_table()
    if local.empty:
        return merged
    pieces = [df for df in (merged, local) if not df.empty]
    if not pieces:
        return merged
    out = pd.concat(pieces, ignore_index=True)
    out["location"] = out["location"].astype(str)
    out["notes_raw"] = out.get("notes_raw", "").astype(str)
    return out.drop_duplicates(
        subset=["date", "location", "magnitude"],
        keep="first",
    )


def _scope_description(scope: str) -> str:
    return {
        "province": "省内匹配",
        "province_empty": "省内无相近震级锚点（已禁止误用全国震例）",
        "china_wide": "全国同级震级（仅当地名为空时）",
        "china_local": "国内本地震例库",
    }.get(scope, scope)


def _llm_summarize_notes(
    notes: list[str],
    location: str,
    magnitude: float,
    *,
    scope: str = "province",
) -> str:
    if scope == "province_empty":
        return ""
    region_label = f"「{location}相近地区」" if scope == "province" else "中国"
    return _llm_summarize_notes_common(
        notes, context=region_label, magnitude=magnitude
    )


def get_wiki_history_impact(
    location: str,
    magnitude: float,
    mag_tolerance: float = 0.5,
    max_cases: int = 8,
    use_llm_notes: bool = True,
) -> dict[str, Any]:
    """返回历史参考行与摘要文本，供 Agent 与校验器使用。"""
    dfs = _load_tables_cached()
    merged = _merge_wiki_and_local(_merge_usable_tables(dfs))
    if merged.empty:
        return {
            "ok": False,
            "error": "未能从维基表格解析出含震级的记录。",
            "text": "",
            "rows": [],
            "scope": None,
        }

    filt, scope = _filter_events(merged, location, magnitude, mag_tolerance)
    if not filt.empty:
        filt = filt.assign(
            _dm=(filt["magnitude"] - float(magnitude)).abs()
        ).sort_values("_dm").drop(columns="_dm")
    top = filt.head(max_cases)
    if top.empty:
        scope_desc = _scope_description(scope)
        extra = ""
        if scope == "province_empty":
            extra = (
                "请勿将其他省份同级震例直接类比；"
                "可结合震区人口密度、建筑设防与实时通报研判。"
            )
        return {
            "ok": True,
            "scope": scope,
            "text": (
                f"范围模式：{scope}（{scope_desc}）\n"
                f"未找到震级在 {magnitude - mag_tolerance:.1f}–{magnitude + mag_tolerance:.1f} "
                f"范围内的省内/区域历史记录。{extra}"
            ),
            "rows": [],
            "llm_notes": None,
        }

    rows_out: list[dict[str, Any]] = []
    note_chunks: list[str] = []
    for _, r in top.iterrows():
        rows_out.append(
            {
                "date": str(r.get("date", "")),
                "magnitude": float(r["magnitude"]),
                "deaths": r.get("deaths_label", "Unknown"),
                "location": str(r.get("location", "")),
                "notes_excerpt": str(r.get("notes_raw", ""))[:400],
            }
        )
        note_chunks.append(str(r.get("notes_raw", "")))

    llm_extra = ""
    if use_llm_notes and note_chunks and scope != "province_empty":
        try:
            llm_extra = _llm_summarize_notes(
                note_chunks, location, magnitude, scope=scope
            )
        except Exception:
            llm_extra = ""

    lines = []
    for item in rows_out:
        lines.append(
            f"{item['date']} | M{item['magnitude']} | 死亡:{item['deaths']} | {item['location'][:80]}"
        )
    text = f"范围模式：{scope}（{_scope_description(scope)}）\n" + "\n".join(lines)
    if llm_extra:
        text += f"\n\nNotes 语义要点：\n{llm_extra}"

    return {
        "ok": True,
        "scope": scope,
        "text": text,
        "rows": rows_out,
        "llm_notes": llm_extra or None,
    }
