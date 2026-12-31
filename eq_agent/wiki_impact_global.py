"""维基百科「全球/国家地震列表」历史影响提取（海外可用）。

设计目标：
- 不再限定中国页面；优先自动定位国家级列表页面（如 List of earthquakes in Japan）
- 解析页面内表格，按震级 ± mag_tolerance 筛选相近案例
- 提取 deaths/damage/notes 等字段，形成可供对齐器使用的摘要文本

注意：
- 维基页面表格列名在不同国家页面间差异较大，解析采用「候选列名匹配」的鲁棒策略
- 当前实现以英文维基为主（en.wikipedia.org），必要时可扩展到其他语言站点
"""

from __future__ import annotations

import re
from typing import Any

import pandas as pd

from eq_agent.geo_aliases import title_matches_country, wiki_titles_for_country
from eq_agent.wiki_common import (
    WIKI_PAGE,
    col_match as _col_match,
    flatten_columns as _flatten_columns,
    llm_summarize_notes as _llm_summarize_notes_common,
    load_tables_from_page as _load_tables_from_page,
    merge_usable_tables as _merge_usable_tables,
    norm_token as _norm_token,
    parse_deaths_label as _parse_deaths_label,
    parse_magnitude as _parse_magnitude,
    pick_columns as _pick_columns,
    title_to_url as _title_to_url,
    wiki_get_with_retries,
)

REQUEST_TIMEOUT = 40
WIKI_API = "https://en.wikipedia.org/w/api.php"


def _is_global_list_title(title: str) -> bool:
    t = str(title or "").lower().strip()
    if t.startswith("lists of "):
        return True
    if "21st-century" in t or "20th-century" in t:
        return True
    if t in {"list of earthquakes", "lists of earthquakes"}:
        return True
    return False


def _title_matches_country(title: str, country_hint: str) -> bool:
    return title_matches_country(title, country_hint)


def _direct_country_titles(country_hint: str) -> list[str]:
    return wiki_titles_for_country(country_hint)


def _row_matches_location(text: str, location_hint: str) -> bool:
    t = str(text or "").lower()
    hint = (location_hint or "").strip()
    if not hint:
        return False
    for part in re.split(r"[\s,，]+", hint):
        p = part.strip()
        if p and p.lower() in t:
            return True
    return hint.lower() in t


def _row_matches_country(text: str, country_hint: str) -> bool:
    if not (country_hint or "").strip():
        return True
    return _row_matches_location(text, country_hint)


def _wiki_api_search(query: str, *, limit: int = 5) -> list[str]:
    params = {
        "action": "query",
        "list": "search",
        "srsearch": query,
        "format": "json",
        "srlimit": str(limit),
    }
    r = wiki_get_with_retries(WIKI_API, params=params)
    data = r.json() or {}
    hits = (((data.get("query") or {}).get("search")) or [])[:limit]
    titles: list[str] = []
    for h in hits:
        title = str(h.get("title") or "").strip()
        if title:
            titles.append(title)
    return titles


def _llm_summarize_notes(notes: list[str], title: str, magnitude: float) -> str:
    return _llm_summarize_notes_common(
        notes, context=f"维基页面「{title}」", magnitude=magnitude
    )


def get_wiki_history_impact_global(
    location: str,
    magnitude: float,
    *,
    country_hint: str = "",
    mag_tolerance: float = 0.5,
    max_cases: int = 8,
    use_llm_notes: bool = True,
) -> dict[str, Any]:
    """海外可用的维基历史锚点：自动定位国家级地震列表并提取相近震级案例。

    返回结构与 get_wiki_history_impact 对齐：
    - ok: bool
    - text: str（可直接粘进简报）
    - rows: list[dict]
    - source_title: str | None
    - scope: str（country/page_wide 等）
    """

    country = (country_hint or "").strip()

    # 1) 候选标题：有 country_hint 时优先直连国家列表页，禁止回退到全球汇总页
    titles: list[str] = []
    if country:
        titles.extend(_direct_country_titles(country))
    search_queries: list[str] = []
    if country:
        search_queries.append(f"List of earthquakes in {country}")
    if location.strip():
        search_queries.append(f"List of earthquakes in {location.strip()}")
    for q in search_queries:
        try:
            titles.extend(_wiki_api_search(q, limit=5))
        except Exception:
            continue

    def _score_title(t: str) -> tuple[int, int, int]:
        tt = t.lower()
        a = 0 if tt.startswith("list of earthquakes in ") else 1
        b = 0 if _title_matches_country(t, country) else 2
        c = 0 if "earthquakes" in tt else 1
        return (a, b, c)

    filtered: list[str] = []
    for t in titles:
        if not t or _is_global_list_title(t):
            continue
        if country and not _title_matches_country(t, country):
            continue
        filtered.append(t)
    titles = list(dict.fromkeys(filtered))
    titles.sort(key=_score_title)

    if not titles and country:
        stub = (
            f"未解析到「{country}」国家级地震列表维基页面；"
            f"建议结合区域深源/浅源机理与 PAGER 研判；"
            f"勿用全球高死亡震例直接对比。"
        )
        return {
            "ok": True,
            "scope": "country_missing",
            "source_title": None,
            "text": stub,
            "rows": [],
            "llm_notes": None,
            "country_hint": country,
        }

    if not titles:
        return {
            "ok": False,
            "error": "维基 API 搜索未返回候选页面标题。",
            "text": "",
            "rows": [],
            "source_title": None,
            "scope": None,
        }

    # 2) 逐页尝试解析，直到找到含「震级列」的可用表
    last_err = ""
    for title in titles[:5]:
        try:
            dfs = _load_tables_from_page(title)
            merged = _merge_usable_tables(dfs)
            if merged.empty:
                continue

            lo, hi = magnitude - mag_tolerance, magnitude + mag_tolerance
            sub = merged[(merged["magnitude"] >= lo) & (merged["magnitude"] <= hi)].copy()
            scope = "country_page" if country else "page_wide"

            if country and not sub.empty:
                country_mask = sub["location"].str.cat(
                    [sub.get("notes_raw", pd.Series("", index=sub.index)).astype(str)],
                    sep=" ",
                ).map(lambda x: _row_matches_country(x, country))
                country_sub = sub[country_mask]
                if not country_sub.empty:
                    sub = country_sub
                    scope = "country_matched"

            if location.strip() and not sub.empty:
                loc_mask = sub["location"].str.cat(
                    [sub.get("notes_raw", pd.Series("", index=sub.index)).astype(str)],
                    sep=" ",
                ).map(lambda x: _row_matches_location(x, location))
                loc_sub = sub[loc_mask]
                if not loc_sub.empty:
                    sub = loc_sub
                    scope = "location_matched"

            if not sub.empty:
                sub = sub.assign(_dm=(sub["magnitude"] - float(magnitude)).abs()).sort_values(
                    "_dm"
                ).drop(columns="_dm")

            top = sub.head(max_cases)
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

            if not rows_out:
                return {
                    "ok": True,
                    "scope": scope,
                    "source_title": title,
                    "text": (
                        f"数据源：{title}\n"
                        f"未找到震级在 {lo:.1f}–{hi:.1f} 范围内的历史记录（模式 {scope}）。"
                    ),
                    "rows": [],
                    "llm_notes": None,
                }

            llm_extra = ""
            if use_llm_notes and note_chunks:
                try:
                    llm_extra = _llm_summarize_notes(note_chunks, title, magnitude)
                except Exception:
                    llm_extra = ""

            lines = []
            for item in rows_out:
                lines.append(
                    f"{item['date']} | M{item['magnitude']} | 死亡:{item['deaths']} | {item['location'][:80]}"
                )
            text = f"数据源：{title}\n范围模式：{scope}\n" + "\n".join(lines)
            if llm_extra:
                text += f"\n\nNotes 语义要点：\n{llm_extra}"

            return {
                "ok": True,
                "scope": scope,
                "source_title": title,
                "text": text,
                "rows": rows_out,
                "llm_notes": llm_extra or None,
            }
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"
            continue

    return {
        "ok": False,
        "error": f"候选页面均未解析到可用表格（最后错误：{last_err}）。",
        "text": "",
        "rows": [],
        "source_title": None,
        "scope": None,
    }
