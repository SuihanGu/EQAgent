"""将 SOP 各步工具输出格式化为对外可读的中文简报。"""

from __future__ import annotations

import json
import re
from typing import Any


def _parse_tri_json(tri_text: str) -> dict[str, Any]:
    s = (tri_text or "").strip()
    if not s:
        return {}
    try:
        val = json.loads(s)
        return val if isinstance(val, dict) else {}
    except json.JSONDecodeError:
        start, end = s.find("{"), s.rfind("}")
        if start >= 0 and end > start:
            try:
                val = json.loads(s[start : end + 1])
                return val if isinstance(val, dict) else {}
            except json.JSONDecodeError:
                return {}
    return {}


def format_wiki_section(wiki: dict[str, Any]) -> str:
    text = (wiki.get("text") or "").strip()
    if not text:
        return wiki.get("error") or "（无维基历史锚点）"

    rows = wiki.get("rows") or []
    if not rows:
        return text

    lines: list[str] = []
    scope = wiki.get("scope") or ""
    title = wiki.get("source_title") or (
        "国内历史震例" if scope in {"province", "province_empty"} else "维基历史震例"
    )
    scope_note = {
        "country_matched": "国家列表 + 区域匹配",
        "location_matched": "国家列表 + 地点匹配",
        "country_page": "国家级地震列表",
        "page_wide": "页面内全量相近震级",
        "province": "省内匹配（含国内本地震例库）",
        "province_empty": "省内无锚点（已禁止误用全国震例）",
        "china_wide": "全国同级震级",
    }.get(scope, scope)

    lines.append(f"**数据源**：{title}（{scope_note}）")
    lines.append("")
    for item in rows[:8]:
        date = str(item.get("date") or "").strip() or "—"
        mag = item.get("magnitude")
        deaths = item.get("deaths") or "Unknown"
        loc = str(item.get("location") or "")[:100]
        lines.append(f"- {date} | **M{mag}** | 死亡:{deaths} | {loc}")

    llm = (wiki.get("llm_notes") or "").strip()
    if not llm and "Notes 语义要点" in text:
        llm = text.split("Notes 语义要点：", 1)[-1].strip()
    if llm:
        lines.append("")
        lines.append("**破坏要点（维基 Notes 摘要）**")
        for part in re.split(r"\n+", llm):
            p = part.strip().lstrip("-•0123456789. ")
            if p:
                lines.append(f"- {p}")

    return "\n".join(lines)


def format_building_section(building: dict[str, Any]) -> str:
    text = (building.get("text") or "").strip()
    if not text:
        return building.get("error") or "（无建筑背景数据）"
    note = (building.get("local_fallback_note") or building.get("auto_note") or "").strip()
    if "无建筑记录" in text:
        body = (
            f"{text}\n\n"
            "**研判说明**：震区不在本地 CSV 覆盖范围内；"
            "物理一致性将主要依据震级、深度、官方通报与实时报道，不强行使用建筑占比。"
        )
    elif int(building.get("n") or -1) == 0:
        body = (
            f"{text}\n\n"
            "**研判说明**：半径内建筑暴露极低或 OSM 无要素，"
            "宜结合人口稀疏区「强震级+低破坏」模式研判。"
        )
    else:
        body = text
    if note:
        body = f"{body}\n\n*{note}*"
    return body


def format_news_section(news: dict[str, Any]) -> str:
    text = (news.get("text") or "").strip()
    if not text or "检索失败" in text:
        return text or "（暂无实时报道）"

    raw = news.get("raw") or {}
    results = raw.get("results") or []
    if not results:
        return text

    lines: list[str] = []
    prefix = news.get("relevance_note") or ""
    if prefix:
        lines.append(prefix)
        lines.append("")

    for i, item in enumerate(results[:6], 1):
        title = (item.get("title") or "（无标题）").strip()
        content = re.sub(r"\s+", " ", (item.get("content") or "")[:200]).strip()
        url = (item.get("url") or "").strip()
        score = item.get("_relevance_score")
        head = f"{i}. **{title}**"
        if score is not None:
            head += f"（相关度 {score}）"
        lines.append(head)
        if content:
            lines.append(f"   {content}")
        if url:
            lines.append(f"   来源：{url}")
        lines.append("")

    if not lines:
        return text
    return "\n".join(lines).strip()


def format_pager_section(pager: dict[str, Any]) -> str:
    text = (pager.get("text") or "").strip()
    if not text:
        label = "CENC/国内通报" if pager.get("domestic_china") else "USGS/PAGER"
        return pager.get("error") or f"（无{label}）"
    return text


def format_tri_section(tri: dict[str, Any]) -> str:
    parsed = tri.get("parsed") or _parse_tri_json(tri.get("text") or "")
    if not parsed:
        return tri.get("text") or tri.get("error") or "（三方对齐未执行）"

    lines = [
        f"- **物理一致性**：{parsed.get('physical_consistency', '—')}",
        f"- **历史一致性**：{parsed.get('historical_consistency', '—')}",
        f"- **官方一致性**：{parsed.get('official_consistency', '—')}",
        f"- **冲突/预警**：{parsed.get('conflicts_or_alerts') or '无'}",
        f"- **实时报道可信度**：{parsed.get('realtime_report_credibility_0_100', '—')} / 100",
        f"- **综合置信度**：**{parsed.get('confidence_0_100', '—')} / 100**",
    ]
    rationale = (parsed.get("rationale") or "").strip()
    if rationale:
        # 去掉冗长后处理标记，保留首段理由
        main = rationale.split("【后处理修正】")[0].strip()
        if main:
            lines.append("")
            lines.append(f"**理由**：{main}")
    fixes = tri.get("postprocess_fixes") or []
    if fixes:
        lines.append("")
        lines.append(f"*系统校正：{'；'.join(fixes)}*")
    return "\n".join(lines)


def format_sop_briefing(
    *,
    location: str,
    magnitude: float,
    epicenter_lat: float,
    epicenter_lon: float,
    radius_km: float,
    depth_km: float | None = None,
    event_time: str = "",
    wiki: dict[str, Any],
    building: dict[str, Any],
    news: dict[str, Any],
    pager: dict[str, Any],
    tri: dict[str, Any],
    include_internal_steps: bool = False,
    is_domestic_china: bool = False,
) -> str:
    """生成可读 Markdown 简报（默认对外风格，可选保留 Step 编号）。"""
    depth_part = f"，深度 {depth_km} km" if depth_km is not None else ""
    time_part = f"，{event_time}" if event_time else ""

    header = (
        f"# 地震灾情研判简报\n\n"
        f"**事件**：{location} M{magnitude}，震中 ({epicenter_lat}, {epicenter_lon})"
        f"{depth_part}{time_part}\n"
    )

    def step(name: str, body: str) -> str:
        return f"## {name}\n\n{body}\n"

    wiki_body = format_wiki_section(wiki)
    bld_body = format_building_section(building)
    news_body = format_news_section(news)
    pager_body = format_pager_section(pager)
    tri_body = format_tri_section(tri)

    pager_title = "官方基准（CENC/国内通报）" if is_domestic_china else "官方基准（USGS/PAGER）"

    sections = [
        header,
        step("历史对比", wiki_body),
        step("背景脆弱性（建筑/区域）", bld_body),
        step("实时灾情研判", news_body),
        step(pager_title, pager_body),
        step("三方对齐与置信度", tri_body),
    ]
    return "\n".join(sections).strip() + "\n"
