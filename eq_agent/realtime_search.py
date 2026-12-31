"""Tavily 检索：地震相关报道（支持即发新闻与既往事件回顾）。"""

from __future__ import annotations

import os
import re
import time
from datetime import date, datetime, timedelta
from typing import Any

from tavily import TavilyClient

from eq_agent.geo_aliases import (
    CHINA_OFFICIAL_NEWS_TOKENS,
    expand_location_tokens,
    noise_terms_for,
)
from eq_agent.region_context import CHINA_NEWS_INCLUDE_DOMAINS

# 与具体国家/事件无关的通用噪声（社交噪声、汇总列表页等）
_GENERIC_NOISE = (
    "facebook.com",
    "instagram.com/reel",
    "list of earthquakes in 2026",
    "wikipedia.org/wiki/list_of_earthquakes",
)

_MILD_SIGNALS = (
    "ruled out tsunami",
    "descartan tsunami",
    "descarta tsunami",
    "no tsunami",
    "no hay fallecid",
    "sin fallecid",
    "no fatalities",
    "no deaths",
    "无伤亡",
    "尚无人员伤亡",
    "暂未收到",
)


def _guess_date_window_from_text(hint: str) -> tuple[str | None, str | None]:
    """从「2023年10月23日」类字符串推断 Tavily start_date/end_date（YYYY-MM-DD）。"""
    m = re.search(r"(20\d{2})年(\d{1,2})月(?:(\d{1,2})日)?", hint)
    if not m:
        return None, None
    y, mo = int(m.group(1)), int(m.group(2))
    d = m.group(3)
    if d:
        day = int(d)
        mid = date(y, mo, day)
        lo = mid - timedelta(days=1)
        hi = mid + timedelta(days=2)
        return lo.isoformat(), hi.isoformat()
    from calendar import monthrange

    last = monthrange(y, mo)[1]
    return f"{y}-{mo:02d}-01", f"{y}-{mo:02d}-{last:02d}"


def _parse_iso_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _extract_mags(text: str) -> list[float]:
    found: list[float] = []
    for m in re.finditer(
        r"(?:M|m(?:agnitude)?|震级|级)\s*[:：]?\s*(\d+(?:\.\d+)?)|"
        r"(\d+(?:\.\d+)?)\s*(?:magnitude|级|级地震)",
        text,
        flags=re.I,
    ):
        g = m.group(1) or m.group(2)
        if g:
            try:
                found.append(float(g))
            except ValueError:
                pass
    return found


def _location_tokens(location: str, extra_terms: str) -> list[str]:
    return expand_location_tokens(location, extra_terms)


def _score_news_item(
    item: dict[str, Any],
    *,
    location: str,
    magnitude: float,
    tokens: list[str],
    window_start: date | None,
    window_end: date | None,
    extra_terms: str = "",
    mag_tolerance: float = 0.6,
    china_domestic: bool = False,
    noise_terms: tuple[str, ...] = (),
) -> int:
    title = (item.get("title") or "").lower()
    content = (item.get("content") or "").lower()
    url = (item.get("url") or "").lower()
    blob = f"{title} {content} {url}"
    score = 0

    if any(n in blob for n in _GENERIC_NOISE):
        score -= 8

    if noise_terms and any(n in blob for n in noise_terms):
        score -= 12 if china_domestic else 8

    if china_domestic:
        if any(x in blob for x in ("中国地震台网", "cenc", "新华社", "央视新闻", "xinhua", "chinadaily")):
            score += 3

    hit_loc = sum(1 for t in tokens if t and t in blob)
    score += min(4, hit_loc * 2)

    mags = _extract_mags(blob)
    if mags:
        best = min(abs(m - magnitude) for m in mags)
        if best <= mag_tolerance:
            score += 5
        elif best <= 1.0:
            score += 1
        else:
            score -= 4

    if window_start and window_end:
        # 从正文/标题抓 YYYY-MM-DD 或 Month DD, YYYY
        iso_dates = re.findall(r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})", blob)
        in_window = False
        for y, mo, d in iso_dates:
            try:
                dt = date(int(y), int(mo), int(d))
                if window_start <= dt <= window_end:
                    in_window = True
                    break
            except ValueError:
                continue
        if in_window:
            score += 4
        elif iso_dates:
            score -= 6

    if any(s in blob for s in _MILD_SIGNALS):
        score += 2

    if "tsunami" in blob or "海啸" in blob:
        score += 1

    if china_domestic and hit_loc == 0 and mags:
        score -= 6

    return score


def _filter_and_rank_results(
    results: list[dict[str, Any]],
    *,
    location: str,
    magnitude: float,
    extra_terms: str,
    start_date: str | None,
    end_date: str | None,
    max_results: int,
    min_score: int = 2,
    china_domestic: bool = False,
) -> tuple[list[dict[str, Any]], str]:
    tokens = _location_tokens(location, extra_terms)
    if china_domestic:
        tokens = list(dict.fromkeys([*tokens, *CHINA_OFFICIAL_NEWS_TOKENS]))
    noise_terms = noise_terms_for(location, extra_terms)
    ws = _parse_iso_date(start_date)
    we = _parse_iso_date(end_date)
    if ws and not we:
        we = ws + timedelta(days=3)
    if we and not ws:
        ws = we - timedelta(days=3)

    if china_domestic:
        min_score = max(min_score, 4)

    scored: list[tuple[int, dict[str, Any]]] = []
    for item in results:
        sc = _score_news_item(
            item,
            location=location,
            magnitude=magnitude,
            tokens=tokens,
            window_start=ws,
            window_end=we,
            extra_terms=extra_terms,
            china_domestic=china_domestic,
            noise_terms=noise_terms,
        )
        item = dict(item)
        item["_relevance_score"] = sc
        if sc >= min_score:
            if china_domestic:
                blob = f"{item.get('title','')} {item.get('content','')}".lower()
                hit_loc = sum(1 for t in tokens if t and t in blob)
                if hit_loc == 0:
                    continue
            scored.append((sc, item))

    scored.sort(key=lambda x: x[0], reverse=True)
    picked = [it for _, it in scored[:max_results]]

    if not picked and results:
        # 放宽：仅当最高分仍为正时才保留一条，避免串台旧闻
        fallback = max(
            results,
            key=lambda it: _score_news_item(
                it,
                location=location,
                magnitude=magnitude,
                tokens=tokens,
                window_start=ws,
                window_end=we,
                extra_terms=extra_terms,
                china_domestic=china_domestic,
                noise_terms=noise_terms,
            ),
        )
        sc = _score_news_item(
            fallback,
            location=location,
            magnitude=magnitude,
            tokens=tokens,
            window_start=ws,
            window_end=we,
            extra_terms=extra_terms,
            china_domestic=china_domestic,
            noise_terms=noise_terms,
        )
        if sc >= min_score or (not china_domestic and sc >= 1):
            fb = dict(fallback)
            fb["_relevance_score"] = sc
            picked = [fb]

    note = ""
    if len(picked) < len(results):
        note = f"（已按事件相关度过滤：{len(results)} → {len(picked)} 条）"
    return picked, note


def _format_snippet(results: list[dict[str, Any]], answer: str | None, max_results: int) -> str:
    lines: list[str] = []
    if answer:
        lines.append(f"摘要：{answer}\n")
    for item in results[:max_results]:
        title = item.get("title") or ""
        content = re.sub(r"\s+", " ", (item.get("content") or "")[:280]).strip()
        url = item.get("url") or ""
        sc = item.get("_relevance_score")
        suffix = f" [相关度 {sc}]" if sc is not None else ""
        lines.append(f"- {title}{suffix}\n  {content}\n  {url}")
    return "\n".join(lines)


def _env_int(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _tavily_search_with_retries(client: TavilyClient, **search_kw: Any) -> dict[str, Any]:
    retries = max(1, _env_int("EQ_TAVILY_RETRIES", 4))
    backoff = max(0.1, _env_float("EQ_TAVILY_BACKOFF_S", 1.2))
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            return client.search(**search_kw)
        except Exception as e:
            last_err = e
            if attempt >= retries - 1:
                raise
            time.sleep(backoff * (2**attempt))
    assert last_err is not None
    raise last_err


def search_realtime_news(
    *,
    location: str,
    magnitude: float,
    extra_terms: str = "",
    max_results: int = 8,
    start_date: str | None = None,
    end_date: str | None = None,
    prefer_breaking: bool = False,
    china_domestic: bool = False,
) -> dict[str, Any]:
    """
    - **即发场景**（默认）：带「最新」、topic=news。
    - **既往事件**：传入 `extra_terms`（含日期/地名更易召回），自动去掉「最新」、
      topic=general，并在未显式传 `start_date`/`end_date` 时尝试从 extra_terms 解析日期窗。
    """
    api_key = os.getenv("TAVILY_API_KEY", "").strip()
    if not api_key:
        return {
            "ok": False,
            "error": "缺少 TAVILY_API_KEY。",
            "text": "",
            "raw": None,
        }

    extra = extra_terms.strip()
    is_archive = bool(extra) or bool(start_date or end_date) or china_domestic
    if prefer_breaking and not china_domestic:
        is_archive = False

    sd, ed = start_date, end_date
    if sd and ed and sd == ed:
        # Tavily 要求 start_date < end_date；T+0 同日传参时自动扩 1 天
        d = _parse_iso_date(sd)
        if d:
            ed = (d + timedelta(days=1)).isoformat()
    if china_domestic:
        q_parts = [
            location,
            f"{magnitude}级地震",
            f"M{magnitude}",
            "中国地震台网",
            "CENC",
            extra or "",
        ]
        q = " ".join(p for p in q_parts if p).strip()
        topic: str = "general"
        if sd is None and ed is None and extra:
            sd, ed = _guess_date_window_from_text(extra)
    elif is_archive:
        q_parts = [location, f"M{magnitude}", "earthquake"]
        if extra:
            q_parts.append(extra)
        q_parts.extend(["tsunami", "casualties"])
        q = " ".join(q_parts)
        topic = "general"
        if sd is None and ed is None and extra:
            sd, ed = _guess_date_window_from_text(extra)
    else:
        q = f"{location} earthquake M{magnitude} casualties tsunami latest"
        if extra:
            q = f"{q} {extra}"
        topic = "news"
        sd, ed = start_date, end_date

    client = TavilyClient(api_key=api_key)
    search_kw: dict[str, Any] = {
        "query": q,
        "topic": topic,
        "max_results": max(max_results * 2, 12),
        "search_depth": "advanced",
    }
    if sd:
        search_kw["start_date"] = sd
    if ed:
        search_kw["end_date"] = ed
    used_domain_filter = False
    if china_domestic:
        search_kw["include_domains"] = list(CHINA_NEWS_INCLUDE_DOMAINS)
        used_domain_filter = True

    def _run_filter(res: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str]:
        return _filter_and_rank_results(
            res,
            location=location,
            magnitude=magnitude,
            extra_terms=extra,
            start_date=sd,
            end_date=ed,
            max_results=max_results,
            china_domestic=china_domestic,
        )

    try:
        raw = _tavily_search_with_retries(client, **search_kw)
        results = list(raw.get("results") or [])
    except Exception as e:
        err = str(e)
        if china_domestic and "include_domains" in search_kw:
            search_kw.pop("include_domains", None)
            try:
                raw = _tavily_search_with_retries(client, **search_kw)
                results = list(raw.get("results") or [])
            except Exception as e2:
                err = str(e2)
                return {
                    "ok": False,
                    "error": f"Tavily 检索失败：{err}",
                    "text": f"Tavily 检索失败：{err}",
                    "raw": None,
                    "query_used": q,
                    "topic": topic,
                }
        else:
            return {
                "ok": False,
                "error": f"Tavily 检索失败：{err}",
                "text": f"Tavily 检索失败：{err}",
                "raw": None,
                "query_used": q,
                "topic": topic,
            }

    if is_archive and not results and (sd or ed):
        search_kw.pop("start_date", None)
        search_kw.pop("end_date", None)
        try:
            raw = _tavily_search_with_retries(client, **search_kw)
            results = list(raw.get("results") or [])
        except Exception as e:
            return {
                "ok": False,
                "error": f"Tavily 二次检索失败：{e}",
                "text": f"Tavily 二次检索失败：{e}",
                "raw": None,
                "query_used": q,
                "topic": topic,
            }

    if is_archive and not results and not china_domestic:
        q2 = f"{location} earthquake {magnitude} {extra or ''}".strip()[:140]
        try:
            raw = _tavily_search_with_retries(
                client,
                query=q2,
                topic="general",
                max_results=max(max_results * 2, 12),
                search_depth="advanced",
                **({"start_date": sd} if sd else {}),
                **({"end_date": ed} if ed else {}),
            )
            results = list(raw.get("results") or [])
            q = q2
        except Exception as e:
            return {
                "ok": False,
                "error": f"Tavily 备用检索失败：{e}",
                "text": f"Tavily 备用检索失败：{e}",
                "raw": None,
                "query_used": q2,
                "topic": "general",
            }

    filtered, relevance_note = _run_filter(results)
    if china_domestic and not filtered and used_domain_filter:
        search_kw.pop("include_domains", None)
        try:
            raw2 = _tavily_search_with_retries(client, **search_kw)
            results2 = list(raw2.get("results") or [])
            if results2:
                raw = raw2
                results = results2
                filtered, relevance_note = _run_filter(results)
                relevance_note = (relevance_note or "") + "（已放宽域名限制二次检索）"
        except Exception:
            pass

    raw["results"] = filtered
    text = _format_snippet(filtered, raw.get("answer"), max_results)
    if china_domestic and not filtered:
        text = "暂无与国内事件相关的权威媒体报道（已过滤海外同级震噪声），待核实。"

    return {
        "ok": True,
        "text": text,
        "raw": raw,
        "query_used": q,
        "topic": topic,
        "relevance_note": relevance_note,
        "filtered_count": len(filtered),
        "raw_count": len(results),
        "china_domestic": china_domestic,
    }
