"""国内官方基准：从 CENC 测定参数与权威通稿构建（替代 USGS/PAGER）。"""

from __future__ import annotations

import re
from typing import Any

# 权威来源域名（优先摘录）
_CENC_OFFICIAL_DOMAINS = (
    "news.cn",
    "xinhuanet.com",
    "mem.gov.cn",
    "cea.gov.cn",
    "ceic.ac.cn",
    "gov.cn",
    "dzj.",
    "地震局",
)

_RESPONSE_PATTERNS = (
    r"([一二三四]级|I{1,3}|IV|V|VI)?\s*应急(?:响应|处置)",
    r"国家地震灾害([一二三四]级)应急响应",
    r"启动.*?([一二三四]级).*?应急",
)


def _is_official_item(item: dict[str, Any]) -> bool:
    url = (item.get("url") or "").lower()
    title = (item.get("title") or "").lower()
    if any(d in url for d in _CENC_OFFICIAL_DOMAINS):
        return True
    if any(k in title for k in ("新华社", "中国地震局", "应急管理部", "地震台网", "正式测定")):
        return True
    return False


def _extract_response_level(text: str) -> str | None:
    blob = text or ""
    for pat in _RESPONSE_PATTERNS:
        m = re.search(pat, blob)
        if m:
            return m.group(0).strip()
    if "三级应急" in blob:
        return "三级应急响应"
    if "四级应急" in blob:
        return "四级应急响应"
    return None


def _snippet(item: dict[str, Any], max_len: int = 220) -> str:
    title = (item.get("title") or "").strip()
    content = re.sub(r"\s+", " ", (item.get("content") or "")[:max_len]).strip()
    url = (item.get("url") or "").strip()
    if content and title not in content[:40]:
        return f"{title}：{content}（{url}）"
    return f"{title}（{url}）"


def build_china_official_baseline(
    *,
    location: str,
    magnitude: float,
    epicenter_lat: float,
    epicenter_lon: float,
    depth_km: float | None = None,
    event_time: str = "",
    news: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """构建国内官方基准摘要，供简报 Step 4 与 tri-checker 使用。"""
    depth_part = f"，震源深度 {depth_km} km" if depth_km is not None else ""
    time_part = event_time.strip() or "（见下方通稿）"

    lines = [
        "中国地震台网（CENC）正式测定摘要",
        f"- 发震时间（北京时间）：{time_part}",
        f"- 震中位置：{location}（{epicenter_lat}°N, {epicenter_lon}°E）",
        f"- 震级：M{magnitude}{depth_part}",
        f"- 信息类型：正式测定通稿",
    ]

    raw = (news or {}).get("raw") or {}
    results = list(raw.get("results") or [])
    official_items = [it for it in results if _is_official_item(it)]
    if not official_items:
        official_items = results[:3]

    response_levels: list[str] = []
    excerpts: list[str] = []
    for item in official_items[:5]:
        blob = f"{item.get('title','')} {item.get('content','')}"
        lvl = _extract_response_level(blob)
        if lvl and lvl not in response_levels:
            response_levels.append(lvl)
        excerpts.append(_snippet(item))

    if response_levels:
        lines.append(f"- 应急响应：{'；'.join(response_levels)}")

    lines.append("")
    lines.append("权威通稿摘录（新华社 / 中国地震局 / 应急管理部等）")
    if excerpts:
        for i, ex in enumerate(excerpts, 1):
            lines.append(f"{i}. {ex}")
    else:
        lines.append("- 暂无权威通稿摘录，请以中国地震台网最新发布为准。")

    text = "\n".join(lines)
    return {
        "ok": True,
        "domestic_china": True,
        "has_pager": False,
        "has_cenc_baseline": True,
        "source": "cenc_domestic",
        "text": text,
        "pager": {},
        "event": {
            "location": location,
            "magnitude": magnitude,
            "lat": epicenter_lat,
            "lon": epicenter_lon,
            "depth_km": depth_km,
            "event_time": event_time,
            "response_levels": response_levels,
        },
        "official_excerpt_count": len(excerpts),
    }
