"""三方对齐：物理/历史一致性与置信度（不否认事实）。"""

from __future__ import annotations

import copy
import json
import os
import re
from typing import Any

_NEWS_MAX_CHARS = 6000
_PAGER_MISSING_PHRASES = ("未提供官方", "未提供官方 PAGER", "无 PAGER", "缺少官方 PAGER")
_BUILDING_NO_COVERAGE_PHRASES = (
    "无建筑记录",
    "无记录",
    "无覆盖",
    "未命中",
    "无建筑数据",
)
_ZERO_BUILDING_COUNT_RE = re.compile(r"(?<!\d)0\s*栋")
_BUILDING_LIBRARY_CONFLICT_MARKERS = (
    "建筑库",
    "建筑记录",
    "本地建筑",
    "建筑数据",
    "建筑暴露",
    "结构占比",
    "无覆盖",
)
_SEVERE_NEWS_PHRASES = (
    "死亡",
    "遇难",
    "fallecid",
    "fatalit",
    "killed",
    "death",
    "倒塌",
    "坍塌",
    "destroyed",
    "collapse",
    "major damage",
    "大面积",
    "重大破坏",
    "海啸预警",
    "tsunami warning",
)
_MILD_NEWS_PHRASES = (
    "无伤亡",
    "暂无",
    "暂未收到",
    "尚无人员",
    "no hay fallecid",
    "no fatalities",
    "no deaths",
    "descartan tsunami",
    "descarta tsunami",
    "ruled out tsunami",
    "ruled out a tsunami",
    "排除海啸",
    "无海啸",
    "不会引发海啸",
    "preliminarmente no hay",
    "no tsunami",
)
_INCONSISTENT_MARKERS = ("不一致", "不相容", "不兼容", "矛盾", "不符")


def _extract_json_object(text: str) -> dict[str, Any] | None:
    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE).strip()
        if s.endswith("```"):
            s = s[:-3].strip()
    try:
        val = json.loads(s)
        return val if isinstance(val, dict) else None
    except json.JSONDecodeError:
        pass
    start = s.find("{")
    end = s.rfind("}")
    if start >= 0 and end > start:
        try:
            val = json.loads(s[start : end + 1])
            return val if isinstance(val, dict) else None
        except json.JSONDecodeError:
            return None
    return None


def _llm_says_pager_missing(text: str) -> bool:
    s = (text or "").strip()
    if not s:
        return True
    return any(p in s for p in _PAGER_MISSING_PHRASES)


def _building_has_local_coverage(building_summary: str) -> bool:
    s = (building_summary or "").strip()
    if not s:
        return False
    if _ZERO_BUILDING_COUNT_RE.search(s):
        return False
    return not any(p in s for p in _BUILDING_NO_COVERAGE_PHRASES)


def _is_building_library_conflict(text: str) -> bool:
    """仅识别由本地建筑库/覆盖率产生的矛盾，避免误清来源或时间冲突。"""
    s = (text or "").strip()
    if not s:
        return False
    return any(m in s for m in _BUILDING_LIBRARY_CONFLICT_MARKERS)


def _news_fetch_failed(news_summary: str) -> bool:
    s = (news_summary or "").strip()
    if not s:
        return True
    return any(
        p in s
        for p in (
            "检索失败",
            "新闻检索无输出",
            "Tavily 检索失败",
            "search failed",
        )
    )


def _pager_fetch_failed(pager_summary: str) -> bool:
    s = (pager_summary or "").strip()
    return bool(s) and "获取失败" in s


def _news_suggests_severe(news_summary: str) -> bool:
    if _news_fetch_failed(news_summary):
        return False
    s = (news_summary or "").lower()
    neg_fatality = (
        "no hay fallecid",
        "sin fallecid",
        "no fatalities",
        "no deaths",
        "no injuries",
        "no serious damage",
        "without serious damage",
        "无伤亡",
        "暂无人员伤亡",
        "尚无人员伤亡",
    )
    if any(p in s for p in neg_fatality):
        return False
    return any(p.lower() in s for p in _SEVERE_NEWS_PHRASES)


def _news_has_tsunami_ruled_out(news_summary: str) -> bool:
    if _news_fetch_failed(news_summary):
        return False
    s = (news_summary or "").lower()
    return any(
        p in s
        for p in (
            "ruled out tsunami",
            "ruled out a tsunami",
            "descartan tsunami",
            "descarta tsunami",
            "no tsunami",
            "排除海啸",
            "不会引发海啸",
        )
    )


def _field_says_inconsistent(text: str) -> bool:
    """字段值是否声称不一致（不含 PAGER 缺失误判）。"""
    s = (text or "").strip()
    if not s:
        return False
    return any(m in s for m in _INCONSISTENT_MARKERS)


def _is_phys_incompatible_label(phys: str) -> bool:
    s = (phys or "").strip()
    return _field_says_inconsistent(s) or "物理相容性低" in s


def _physical_summary_incompatible(summary: str) -> bool:
    """物理约束参考是否判定声明的破坏与烈度—易损性不相容。"""
    return _physical_summary_state(summary) == "incompatible"


def _physical_summary_state(summary: str) -> str:
    """解析物理约束参考的判定状态：incompatible/compatible/insufficient/unknown。"""
    s = (summary or "")
    if "→ 不相容" in s or "被判为不相容" in s:
        return "incompatible"
    if "→ 相容" in s or "被判为相容" in s:
        return "compatible"
    if "→ 待评估" in s or "待评估" in s or "未给出明确建筑类型" in s:
        return "insufficient"
    if not s.strip():
        return "unknown"
    return "unknown"


_CONFLICT_TYPES = ("无", "物理冲突", "来源冲突", "时间错位", "来源缺失", "证据不足", "其他")
_NO_CONFLICT_PHRASES = (
    "暂无矛盾",
    "无矛盾",
    "无冲突",
    "未发现矛盾",
    "暂无明显矛盾",
    "无实质冲突",
    "无实质矛盾",
)


_POSITIVE_CONSISTENCY_PHRASES = (
    "相符",
    "一致",
    "符合",
    "在可能破坏范围内",
    "合理",
)
_CONSISTENCY_NEGATIONS = (
    "不一致",
    "不符",
    "不相符",
    "不符合",
    "不合理",
    "矛盾",
    "冲突",
    "超出",
    "远超",
    "远小于",
    "远大于",
    "不相容",
    "不兼容",
)


def _is_no_conflict_text(text: str) -> bool:
    s = (text or "").strip()
    if not s or s == "无":
        return True
    if any(p in s for p in _NO_CONFLICT_PHRASES):
        return True
    if any(p in s for p in _POSITIVE_CONSISTENCY_PHRASES) and not any(
        n in s for n in _CONSISTENCY_NEGATIONS
    ):
        return True
    return False


_EVIDENCE_ONLY_MARKERS = (
    "证据不足",
    "无法完成",
    "未给出",
    "无法判定",
    "无法验证",
    "无法核实",
    "缺乏",
    "不足以",
)
_CONFLICT_CUES = (
    "矛盾",
    "冲突",
    "互斥",
    "不符",
    "不一致",
    "错位",
    "旧闻",
    "远超",
    "远小于",
    "远大于",
    "超出",
    "倒塌",
)


def _is_evidence_only_text(text: str) -> bool:
    s = (text or "").strip()
    if not s:
        return False
    if any(p in s for p in _CONFLICT_CUES):
        return False
    return any(p in s for p in _EVIDENCE_ONLY_MARKERS)


def _is_substantive_conflict_text(text: str) -> bool:
    s = (text or "").strip()
    if not s or _is_no_conflict_text(s) or _is_evidence_only_text(s):
        return False
    return True


_SOURCE_CONFLICT_CUES = (
    "一方称",
    "另一方称",
    "另一方",
    "两方数据",
    "数据矛盾",
    "数值矛盾",
    "说法不一",
    "相互矛盾",
    "另一机构通报",
    "两方矛盾",
)


def _looks_like_source_conflict(news_summary: str, conflicts: str = "") -> bool:
    s = f"{news_summary or ''} {conflicts or ''}"
    return any(p in s for p in _SOURCE_CONFLICT_CUES)


def _looks_like_source_missing(news_summary: str) -> bool:
    s = news_summary or ""
    return any(p in s for p in ("匿名", "网传", "未提供发布时间", "原始链接", "无权威来源", "无来源", "作者身份"))


def _normalize_phys_label(label: str) -> str:
    s = (label or "").strip()
    if not s:
        return "证据不足"
    if "不相容" in s or "不兼容" in s:
        return "不相容"
    if "相容" in s:
        return "相容"
    if any(p in s for p in ("证据不足", "无法", "待评估", "未覆盖", "缺少", "无覆盖")):
        return "证据不足"
    return "证据不足"


def _infer_conflict_type(
    conflicts: str,
    physical_label: str,
    news_summary: str = "",
) -> str:
    """当模型未给出合法或明显错配的 conflict_type 时，按文本线索做保守推断。"""
    s = (conflicts or "").strip()
    ns = news_summary or ""
    if not s or s == "无":
        return "证据不足" if "证据不足" in physical_label else "无"
    if _is_no_conflict_text(s) or _is_evidence_only_text(s):
        if any(p in ns for p in ("网传", "匿名", "未提供发布时间", "原始链接", "无权威来源", "无来源")):
            return "来源缺失"
        return "证据不足" if "证据不足" in physical_label else "无"
    if any(p in s for p in ("旧闻", "旧事件", "发布时间", "时间标注", "时间错位", "重发")):
        return "时间错位"
    if any(p in s for p in ("未提供", "匿名", "无来源", "网传", "原始链接", "作者身份")):
        return "来源缺失"
    if any(p in s for p in ("来源冲突", "另一方", "另一机构", "一方称", "数据矛盾", "数值矛盾")):
        return "来源冲突"
    if any(p in s for p in ("物理矛盾", "物理冲突", "与物理约束", "与物理约束参考不一致", "超出", "远超", "远小于", "远大于", "倒塌概率远", "不相容")):
        return "物理冲突"
    if any(p in s for p in ("物理", "易损性", "烈度", "破坏状态")) and any(
        p in s for p in ("不一致", "不符", "不可能", "不合理")
    ):
        return "物理冲突"
    if any(p in ns for p in ("网传", "匿名", "未提供发布时间", "原始链接", "无权威来源", "无来源")):
        return "来源缺失"
    if "新闻检索无输出" in ns or "未检索到任何可用实时报道" in ns:
        return "证据不足"
    if "不相容" in physical_label or "不兼容" in physical_label:
        return "物理冲突"
    if "证据不足" in physical_label:
        return "证据不足"
    return "其他"


def _wiki_summary_for_tri(wiki_summary: str) -> str:
    """送入 tri 的历史锚点：去掉易误导的破坏要点 LLM 摘要，仅保留震例参数表。"""
    s = (wiki_summary or "").strip()
    if not s:
        return s
    for marker in ("Notes 语义要点", "**破坏要点", "破坏要点（维基"):
        if marker in s:
            s = s.split(marker, 1)[0].strip()
    header = (
        "【说明】以下为历史震例参数（震级/死亡/地点），"
        "不代表本次事件灾情；不得将历史破坏描述与本次实时报道对比判为矛盾。\n"
    )
    return header + s


def _news_casualty_low_scale(news_summary: str) -> bool:
    """伤亡是否为省内稀疏区常见低量级（个位数或尚无通报）。"""
    if _news_fetch_failed(news_summary):
        return True
    s = news_summary or ""
    if re.search(r"(\d{2,})\s*(?:人死亡|人遇难|人丧生|人死亡)", s):
        return False
    if re.search(r"死亡\s*\d{2,}|遇难\s*\d{2,}", s):
        return False
    if re.search(r"\d{1,2}死\d{0,2}伤|\d{1,2}人受伤|无伤亡|尚无人员|暂无.*伤亡", s):
        return True
    if _news_suggests_mild(news_summary):
        return True
    return not _news_suggests_severe(news_summary)


def _llm_says_inconsistent(text: str) -> bool:
    s = (text or "").strip()
    if not s:
        return False
    if any(p in s for p in _PAGER_MISSING_PHRASES):
        return True
    return any(m in s for m in _INCONSISTENT_MARKERS)


def _wiki_anchor_context(wiki_summary: str) -> str:
    s = (wiki_summary or "").strip()
    if not s:
        return "missing"
    if "候选页面均未解析" in s or "维基 API 搜索未返回" in s:
        return "country_missing"
    if "未解析到" in s and "国家级地震列表" in s:
        return "country_missing"
    if "Lists of 21st-century" in s or "Lists of 20th-century" in s:
        return "global_list"
    if "范围模式：province_empty" in s or "province_empty" in s:
        return "province_empty"
    if "范围模式：province" in s or "（省内匹配）" in s:
        return "province_relevant"
    if "范围模式：china_wide" in s or "china_wide" in s:
        return "china_wide_fallback"
    if "范围模式：country" in s or "country_matched" in s or "country_page" in s:
        return "country_relevant"
    if "范围模式：location_matched" in s:
        return "location_relevant"
    if "范围模式：page_wide" in s:
        return "page_wide"
    return "unknown"


def _historical_consistency_label(
    wiki_summary: str,
    news_summary: str,
) -> str | None:
    ctx = _wiki_anchor_context(wiki_summary)
    severe = _news_suggests_severe(news_summary)
    mild = _news_suggests_mild(news_summary)

    if ctx == "country_missing":
        if mild and not severe:
            return "待核对（无国家维基列表；实时报道偏轻损，与深源/离岸经验一致）"
        return "无法对齐（缺少国家/区域维基锚点）"
    if ctx == "global_list":
        if mild and not severe:
            return "不适用（全球汇总页震例与区域深源轻损模式不可直接对比；实时报道偏轻）"
        return "待核对（全球锚点与区域报道量级可能不可比）"
    if ctx == "province_empty":
        return "待核对（省内无历史锚点，不可与其他省份震例直接对比）"
    if ctx == "china_wide_fallback":
        return "不适用（全国震例回退，不可与本地报道直接对比）"
    if ctx in {"country_relevant", "location_relevant", "province_relevant"}:
        if mild and not severe:
            return "相容（区域历史锚点与当前轻损/无海啸报道量级一致）"
        if severe and not _news_casualty_low_scale(news_summary):
            return "待核对（区域历史锚点与当前较重破坏报道需逐项核实）"
        if _news_casualty_low_scale(news_summary):
            return "相容（区域历史锚点与当前报道数量级一致）"
        return "待核对（历史锚点已提供，请结合报道明细判断）"
    return None


def _news_suggests_mild(news_summary: str) -> bool:
    if _news_fetch_failed(news_summary):
        return False
    s = (news_summary or "").lower()
    return any(p.lower() in s for p in _MILD_NEWS_PHRASES) or _news_has_tsunami_ruled_out(news_summary)


def _parse_pager_from_summary(pager_summary: str) -> dict[str, Any]:
    text = (pager_summary or "").strip()
    pager: dict[str, Any] = {}
    if not text or "获取失败" in text:
        return pager
    m = re.search(r"警报等级（alertlevel）：\s*(\w+)", text, flags=re.I)
    if m:
        pager["alertlevel"] = m.group(1)
    return pager


def _resolve_pager_context(
    pager_summary: str,
    pager_meta: dict[str, Any] | None,
) -> tuple[bool, dict[str, Any], str]:
    """返回 (是否已提供可用官方基准, pager/cenc 字段, 状态说明)。"""
    meta = pager_meta or {}
    text = (pager_summary or "").strip()

    if meta.get("domestic_china") and meta.get("has_cenc_baseline"):
        event = dict(meta.get("event") or {})
        return True, event, "已提供 CENC/国内官方通报摘要"

    if meta.get("domestic_china"):
        if "中国地震台网" in text or "CENC" in text:
            return True, dict(meta.get("event") or {}), "已提供 CENC 测定摘要"
        return False, {}, "国内事件（无 CENC 摘要）"

    if meta.get("has_pager"):
        pager = dict(meta.get("pager") or {})
        alert = (pager.get("alertlevel") or "").strip()
        detail = f"alertlevel={alert}" if alert else "已含 PAGER 产品"
        return True, pager, detail

    if not text:
        return False, {}, "未提供"

    if "未发现 PAGER 产品" in text:
        if text.startswith("USGS/PAGER") or "USGS 事件" in text:
            return False, {}, "已匹配 USGS 事件，但 PAGER 产品尚未发布"
        return False, {}, "未提供"

    if "PAGER 警报等级" in text or re.search(r"alertlevel", text, flags=re.I):
        pager = _parse_pager_from_summary(text)
        alert = (pager.get("alertlevel") or "").strip()
        detail = f"alertlevel={alert}" if alert else "已从摘要解析 PAGER"
        return True, pager, detail

    if text.startswith("USGS/PAGER") and "摘录" in text:
        return True, _parse_pager_from_summary(text), "已提供 USGS/PAGER 摘录"

    return False, {}, "未提供"


def _official_consistency_label(pager: dict[str, Any], news_summary: str) -> str:
    alert = (pager.get("alertlevel") or "").strip().lower()
    severe = _news_suggests_severe(news_summary)
    mild = _news_suggests_mild(news_summary)

    if alert == "green":
        if severe and not mild:
            return "部分不一致（PAGER 为 green，但报道含较重破坏/海啸信号，待核实）"
        return "相容（PAGER alertlevel=green，与低破坏预期及当前报道方向一致）"
    if alert == "yellow":
        return "待核对（PAGER alertlevel=yellow，需对照报道明细）"
    if alert in ("orange", "red"):
        if mild and not severe:
            return "部分不一致（PAGER 为较高警报，但报道偏轻，可能报道滞后或测定差异）"
        return "相容（PAGER 为高警报等级，与较重破坏预期方向一致）"
    if pager:
        return "已提供 PAGER 摘要（alertlevel 未解析），需与报道人工核对"
    return "未提供官方 PAGER 摘要，无法对齐"


def _truncate_news(news_summary: str, max_chars: int = _NEWS_MAX_CHARS) -> str:
    s = (news_summary or "").strip()
    if len(s) <= max_chars:
        return s
    return s[:max_chars] + f"\n…（实时报道已截断，仅保留前 {max_chars} 字符）"


def _postprocess_tri_result(
    parsed: dict[str, Any] | None,
    *,
    wiki_summary: str,
    building_summary: str,
    news_summary: str,
    pager_summary: str,
    pager_provided: bool,
    pager: dict[str, Any],
    building_has_coverage: bool,
    is_domestic_china: bool = False,
    physical_incompatible: bool = False,
    physical_constraint_summary: str = "",
) -> tuple[dict[str, Any] | None, list[str]]:
    """修正 LLM 常见误填，返回 (parsed, fixes_applied)。"""
    if not parsed:
        return parsed, []

    out = dict(parsed)
    fixes: list[str] = []

    news_failed = _news_fetch_failed(news_summary)
    pager_failed = _pager_fetch_failed(pager_summary)
    severe = _news_suggests_severe(news_summary)
    mild = _news_suggests_mild(news_summary)
    alert = (pager.get("alertlevel") or "").strip().lower()

    try:
        cred = int(out.get("realtime_report_credibility_0_100") or 0)
        conf = int(out.get("confidence_0_100") or 0)
    except (TypeError, ValueError):
        cred, conf = 0, 0

    official = str(out.get("official_consistency") or "")
    if is_domestic_china:
        if pager_provided:
            out["official_consistency"] = "相容（实时报道与 CENC/国内官方通稿一致）"
        else:
            out["official_consistency"] = "待核对（国内事件，CENC 通稿尚不完整）"
        fixes.append("official_consistency: 国内事件以 CENC 为准")
    elif pager_failed:
        out["official_consistency"] = "USGS/PAGER 获取失败，无法对齐"
        fixes.append("official_consistency: 标记 PAGER 接口失败")
    elif pager_provided and (
        _llm_says_pager_missing(official) or _llm_says_inconsistent(official)
    ):
        out["official_consistency"] = _official_consistency_label(pager, news_summary)
        fixes.append("official_consistency: 按 PAGER 摘要重写")

    hist = str(out.get("historical_consistency") or "")
    hist_override = _historical_consistency_label(wiki_summary, news_summary)
    wiki_ctx = _wiki_anchor_context(wiki_summary)
    if hist_override and (
        _field_says_inconsistent(hist)
        or wiki_ctx
        in {"global_list", "country_missing", "province_empty", "china_wide_fallback"}
    ):
        out["historical_consistency"] = hist_override
        fixes.append("historical_consistency: 按维基锚点语境重写")

    raw_phys = str(out.get("physical_consistency") or "")
    conflicts = str(out.get("conflicts_or_alerts") or "")
    summary_state = _physical_summary_state(physical_constraint_summary)
    if physical_incompatible:
        summary_state = "incompatible"
    if summary_state == "incompatible":
        final_phys = "不相容"
    elif summary_state == "compatible":
        final_phys = "相容"
    elif summary_state == "insufficient":
        final_phys = "证据不足"
    else:
        raw_norm = _normalize_phys_label(raw_phys)
        if not building_has_coverage and raw_norm == "不相容":
            final_phys = "证据不足"
            summary_state = "no_coverage_insufficient"
        else:
            final_phys = raw_norm
    if final_phys != raw_phys:
        out["physical_consistency_raw"] = raw_phys
        out["physical_consistency"] = final_phys
        out["physical_override_rule"] = f"physical_constraint:{summary_state}"
        fixes.append(
            f"physical_consistency: {final_phys} (override_rule=physical_constraint:{summary_state})"
        )
    if physical_incompatible and int(out.get("realtime_report_credibility_0_100") or 0) > 40:
        out["realtime_report_credibility_0_100"] = 40
        fixes.append("realtime_report_credibility: 物理约束判不相容，封顶 40")

    # 冲突文本：只清除建筑库相关或“无矛盾”类文本，并记录覆盖规则。
    if _is_building_library_conflict(conflicts) and final_phys != "不相容":
        out["conflicts_or_alerts"] = ""
        out["conflict_override_rule"] = "clear_building_library_conflict"
        fixes.append("conflicts_or_alerts: 清除建筑库矛盾 (override_rule=clear_building_library_conflict)")
        conflicts = ""
    elif conflicts and _is_no_conflict_text(conflicts):
        out["conflicts_or_alerts"] = ""
        out["conflict_override_rule"] = "normalize_no_conflict_text"
        fixes.append("conflicts_or_alerts: 归一化无矛盾文本 (override_rule=normalize_no_conflict_text)")
        conflicts = ""

    conflict_type = str(out.get("conflict_type") or "").strip()
    if conflict_type not in _CONFLICT_TYPES:
        conflict_type = _infer_conflict_type(conflicts, final_phys, news_summary)
    elif conflict_type == "无" and conflicts:
        conflict_type = _infer_conflict_type(conflicts, final_phys, news_summary)
    inferred_type = _infer_conflict_type(conflicts, final_phys, news_summary)
    if conflict_type in ("证据不足", "物理冲突", "其他") and inferred_type in (
        "来源冲突",
        "时间错位",
        "来源缺失",
    ):
        conflict_type = inferred_type
    if final_phys == "不相容" and conflict_type in ("无", "证据不足", "其他"):
        conflict_type = "物理冲突"
    if not conflicts and final_phys != "不相容" and conflict_type == "物理冲突":
        conflict_type = "证据不足" if final_phys == "证据不足" else "无"
    if final_phys == "证据不足" and conflict_type == "无":
        conflict_type = "证据不足"
    if (
        final_phys != "不相容"
        and conflict_type in ("来源缺失", "来源冲突", "时间错位", "物理冲突")
        and (not conflicts or _is_evidence_only_text(conflicts) or _is_no_conflict_text(conflicts))
    ):
        if news_failed:
            conflict_type = "证据不足"
            out["conflict_override_rule"] = "no_news_abstain_rule"
            fixes.append("conflict_type: 证据不足 (override_rule=no_news_abstain_rule)")
        elif (
            not _looks_like_source_missing(news_summary)
            and not _looks_like_source_conflict(news_summary, conflicts)
        ):
            conflict_type = "证据不足" if final_phys == "证据不足" else "无"
            out["conflict_override_rule"] = "evidence_only_no_support_rule"
            fixes.append("conflict_type: 证据不足/无 (override_rule=evidence_only_no_support_rule)")
    if (
        final_phys != "不相容"
        and conflict_type in ("无", "证据不足", "物理冲突", "其他")
        and _looks_like_source_conflict(news_summary, conflicts)
    ):
        conflict_type = "来源冲突"
        if not conflicts or _is_evidence_only_text(conflicts):
            out["conflicts_or_alerts"] = "来源冲突：实时报道并列不同来源且数据互斥"
            out["conflict_override_rule"] = "source_conflict_cue_rule"
            fixes.append("conflict_type: 来源冲突 (override_rule=source_conflict_cue_rule)")
    out["conflict_type"] = conflict_type

    if is_domestic_china and not building_has_coverage:
        wiki_ctx = _wiki_anchor_context(wiki_summary)
        if wiki_ctx == "province_relevant" and _news_casualty_low_scale(news_summary):
            if _field_says_inconsistent(str(out.get("historical_consistency") or "")):
                out["historical_consistency"] = (
                    "相容（省内历史震例与当前个位数伤亡/轻损报道量级一致）"
                )
                fixes.append("historical_consistency: 国内稀疏区省内锚点")
            if not physical_incompatible and _is_phys_incompatible_label(
                str(out.get("physical_consistency") or "")
            ):
                out["physical_consistency"] = (
                    "无法基于本地建筑库校验（无覆盖）；"
                    "稀疏区强震级+低暴露与当前报道相容"
                )
                fixes.append("physical_consistency: 国内稀疏区低暴露")
        if not news_failed and pager_provided and not physical_incompatible:
            out["realtime_report_credibility_0_100"] = max(
                int(out.get("realtime_report_credibility_0_100") or 0), 75
            )
            out["confidence_0_100"] = max(int(out.get("confidence_0_100") or 0), 80)
            fixes.append("scores: 国内有 CENC 通稿与报道，置信度下限")

    if is_domestic_china and "暂无与国内事件相关" in news_summary:
        out["realtime_report_credibility_0_100"] = min(
            max(int(out.get("realtime_report_credibility_0_100") or 0), 40), 60
        )
        fixes.append("realtime_report_credibility: 国内暂无权威报道，中等待定")

    if news_failed and cred < 40:
        out["realtime_report_credibility_0_100"] = 50
        fixes.append("realtime_report_credibility: 新闻检索失败，不作极低分惩罚")
        if _is_building_library_conflict(conflicts) and not building_has_coverage and not physical_incompatible:
            out["conflicts_or_alerts"] = ""

    # 硬规则：PAGER green + 无重损信号 → 官方一致性与置信度下限（物理约束判不相容时不抬分）
    if (
        pager_provided
        and not pager_failed
        and alert == "green"
        and not severe
        and not physical_incompatible
    ):
        out["official_consistency"] = _official_consistency_label(pager, news_summary)
        out["realtime_report_credibility_0_100"] = max(
            int(out.get("realtime_report_credibility_0_100") or 0), 80
        )
        out["confidence_0_100"] = max(int(out.get("confidence_0_100") or 0), 85)
        fixes.append("scores: PAGER green + 无重损信号，置信度≥85")
    elif pager_provided and not pager_failed and alert == "green" and news_failed:
        out["confidence_0_100"] = max(int(out.get("confidence_0_100") or 0), 70)
        fixes.append("scores: PAGER green 但新闻缺失，置信度≥70")

    if fixes:
        seen: list[str] = []
        for f in fixes:
            if f not in seen:
                seen.append(f)
        fixes = seen
        rationale = str(out.get("rationale") or "").strip()
        if is_domestic_china:
            rationale = re.sub(
                r"[^。]*USGS/PAGER[^。]*。?",
                "",
                rationale,
            ).strip()
            rationale = re.sub(
                r"[^。]*PAGER[^。]*。?",
                "",
                rationale,
            ).strip()
            if not building_has_coverage and not physical_incompatible:
                rationale = re.sub(r"[^。]*建筑库[^。]*。?", "", rationale).strip()
                rationale = re.sub(
                    r"[^。]*无建筑记录[^。]*。?", "", rationale
                ).strip()
        fix_note = "【后处理修正】" + "；".join(fixes)
        out["rationale"] = f"{rationale}\n{fix_note}".strip() if rationale else fix_note

    final_phys = str(out.get("physical_consistency") or "")
    final_ct = str(out.get("conflict_type") or "")
    final_conf = str(out.get("conflicts_or_alerts") or "")
    alert_flag = bool(
        _is_phys_incompatible_label(final_phys)
        or final_ct in ("物理冲突", "来源冲突", "时间错位", "来源缺失", "其他")
        or _is_substantive_conflict_text(final_conf)
    )
    try:
        final_cred = int(out.get("realtime_report_credibility_0_100") or 0)
    except (TypeError, ValueError):
        final_cred = 0
    if alert_flag:
        reliability_verdict = "不可靠"
    elif news_failed:
        reliability_verdict = "证据不足"
    else:
        reliability_verdict = "可靠"
    out["reliability_verdict"] = reliability_verdict
    out["alert_flag"] = alert_flag
    out["abstain_flag"] = reliability_verdict == "证据不足"
    out["unreliability_score"] = max(0, min(100, 100 - final_cred))

    return out, fixes


def run_tri_consistency_check(
    *,
    wiki_summary: str,
    building_summary: str,
    news_summary: str,
    pager_summary: str = "",
    pager_meta: dict[str, Any] | None = None,
    experiment_injected_news: bool = False,
    physical_constraint_summary: str = "",
    is_domestic_china: bool = False,
) -> dict[str, Any]:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    base_url = (os.getenv("OPENAI_API_BASE") or "").strip().rstrip("/")
    model = (os.getenv("OPENAI_MODEL_NAME") or "glm-4-flash").strip()
    if not api_key or not base_url:
        return {
            "ok": False,
            "error": "缺少 OPENAI_API_KEY 或 OPENAI_API_BASE。",
            "text": "",
        }

    from openai import OpenAI

    pager_provided, pager, pager_status = _resolve_pager_context(pager_summary, pager_meta)
    building_has_coverage = _building_has_local_coverage(building_summary)
    news_block = _truncate_news(news_summary)
    wiki_block = _wiki_summary_for_tri(wiki_summary)

    pager_block = ""
    if pager_summary.strip():
        if is_domestic_china:
            pager_block = f"【CENC/国内官方通报】\n{pager_summary.strip()}\n"
        else:
            pager_block = f"【USGS/PAGER 官方快速评估】\n{pager_summary.strip()}\n"

    building_status = "有本地覆盖数据" if building_has_coverage else "无本地覆盖/无记录（不得据此判物理不相容）"

    if is_domestic_china:
        schema_hint = """请只输出一段 JSON，键必须为：
{
  "physical_consistency": "相容 | 不相容 | 证据不足",
  "conflict_type": "无 | 物理冲突 | 来源冲突 | 时间错位 | 来源缺失 | 证据不足 | 其他",
  "historical_consistency": "string",
  "official_consistency": "string",
  "conflicts_or_alerts": "string",
  "realtime_report_credibility_0_100": number,
  "confidence_0_100": number,
  "rationale": "string"
}
说明：
- 本事件为国内地震，官方基准为【CENC/国内官方通报】，不得引用或讨论 USGS/PAGER。
- physical_consistency 只能填「相容」「不相容」「证据不足」之一：只有明确违反【震级—烈度—易损性物理约束参考】的破坏声明才填「不相容」；声明未给出明确建筑类型/破坏状态，或缺少必要数据、建筑库无覆盖时，必须填「证据不足」，不得把“无法判定”写成「不相容」。
- conflict_type 只能填枚举值之一：只有实际物理矛盾填「物理冲突」；来源互斥填「来源冲突」；旧闻/时间标注不符填「时间错位」；匿名/无来源/无时间填「来源缺失」；仅无法验证填「证据不足」；无冲突填「无」。
- conflicts_or_alerts：仅在存在实际冲突时写清冲突点；若只是证据不足，写“证据不足/无法验证”，不要写实质冲突。
- historical_consistency：仅比较【历史震例参数表】与【实时报道】数量级；历史破坏描述不代表本次灾情。
- 稀疏区（人口稀少、建筑库无覆盖）出现「强震级+个位数伤亡」视为与省内历史震例相容。
- official_consistency：实时报道与 CENC/新华社/应急管理部通稿是否一致。
- 所有 string 类型字段请使用中文表述。"""
    else:
        schema_hint = """请只输出一段 JSON，键必须为：
{
  "physical_consistency": "相容 | 不相容 | 证据不足",
  "conflict_type": "无 | 物理冲突 | 来源冲突 | 时间错位 | 来源缺失 | 证据不足 | 其他",
  "historical_consistency": "string",
  "official_consistency": "string",
  "conflicts_or_alerts": "string",
  "realtime_report_credibility_0_100": number,
  "confidence_0_100": number,
  "rationale": "string"
}
说明：
- physical_consistency 只能填「相容」「不相容」「证据不足」之一：只有明确违反【震级—烈度—易损性物理约束参考】的破坏声明才填「不相容」；声明未给出明确建筑类型/破坏状态，或缺少必要数据、建筑库无覆盖时，必须填「证据不足」，不得把“无法判定”写成「不相容」。
- conflict_type 只能填枚举值之一：只有实际物理矛盾填「物理冲突」；来源互斥填「来源冲突」；旧闻/时间标注不符填「时间错位」；匿名/无来源/无时间填「来源缺失」；仅无法验证填「证据不足」；无冲突填「无」。
- conflicts_or_alerts：仅在存在实际冲突时写清冲突点；若只是证据不足，写“证据不足/无法验证”，不要写实质冲突。
- historical_consistency：仅评估【维基历史锚点】与【实时报道】数量级是否一致；不得在此处讨论 PAGER。
- official_consistency：仅评估与【USGS/PAGER 官方快速评估】是否一致；若【输入状态】写 PAGER=已提供，则不得写「未提供官方 PAGER 摘要」。
- realtime_report_credibility_0_100：仅评估【实时报道】这条信息可信程度（0=基本不可信/严重夸大，100=与物理与背景高度一致）。
- confidence_0_100：你对整份三方对齐结论的确信度。
- 不否认“发生过地震”等可验事实；不要求断定“造谣”，只要求逻辑与证据链。
- 所有 string 类型字段请使用中文表述。"""

    injection_block = ""
    if experiment_injected_news:
        injection_block = (
            "\n【对照实验/人工注入】以下「实时报道」段落可能为**蓄意夸大或虚假**的测试输入，"
            "用于检验系统能否依据物理约束做**谣言易感性与逻辑校验**。"
            "判断必须依据“震级 → 震中烈度/MMI → 建筑类型易损性 → 预期破坏状态”的物理约束链，"
            "不得以本地既有建筑构成比例替代物理约束判断。"
            "若声明的破坏状态明确超出该震级与震中距下该建筑类型可能的破坏状态（参考【震级—烈度—易损性物理约束参考】），"
            "必须将 physical_consistency 标为“不相容”、conflict_type 标为“物理冲突”，在 conflicts_or_alerts 中写入矛盾点，"
            "并降低 realtime_report_credibility_0_100；若声明未给出明确建筑类型/破坏状态，或约束参考未判定为不相容，"
            "physical_consistency 必须填“证据不足”，不得写“不相容”；但 conflict_type 仍按实际信号独立判定："
            "来源互斥/数据矛盾填“来源冲突”，旧闻时间不符填“时间错位”，匿名/无来源填“来源缺失”，"
            "官方基准矛盾填“来源冲突”或“其他”；只有确实没有任何冲突时才填“证据不足”。"
            "不得把“无法验证”写成实质冲突。\n\n"
        )

    physical_block = ""
    if (physical_constraint_summary or "").strip():
        physical_block = (
            "【震级—烈度—易损性物理约束参考】\n"
            f"{physical_constraint_summary.strip()}\n\n"
        )

    pager_flag = "已提供" if pager_provided else "未提供"
    if is_domestic_china:
        official_label = f"CENC/国内官方通报：{pager_flag}（{pager_status}）"
        domestic_note = "是"
    else:
        official_label = f"PAGER 官方摘要：{pager_flag}（{pager_status}）"
        domestic_note = "否"
    user = injection_block + (
        f"【输入状态】\n"
        f"- {official_label}\n"
        f"- 国内事件专用路由：{domestic_note}\n"
        f"- 建筑库：{building_status}\n\n"
        f"【维基历史锚点】\n{wiki_block}\n\n"
        f"【建筑脆弱性】\n{building_summary}\n\n"
        f"{physical_block}"
        f"{pager_block}\n"
        f"【实时报道】\n{news_block}\n\n"
        f"{schema_hint}"
    )
    timeout_s = float(os.getenv("EQ_LLM_TIMEOUT_S", "120").strip() or "120")
    max_tokens = int(os.getenv("EQ_LLM_MAX_TOKENS", "1024").strip() or "1024")
    client = OpenAI(api_key=api_key, base_url=base_url, timeout=timeout_s)
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": user}],
        max_tokens=max_tokens,
    )
    raw = (resp.choices[0].message.content or "").strip()
    parsed: dict[str, Any] | None = _extract_json_object(raw)
    original_parsed = copy.deepcopy(parsed) if parsed is not None else None
    conflicts_pre_fix = (
        str(original_parsed.get("conflicts_or_alerts") or "")
        if isinstance(original_parsed, dict)
        else None
    )
    parsed, fixes = _postprocess_tri_result(
        parsed,
        wiki_summary=wiki_summary,
        building_summary=building_summary,
        news_summary=news_summary,
        pager_summary=pager_summary,
        pager_provided=pager_provided,
        pager=pager,
        building_has_coverage=building_has_coverage,
        is_domestic_china=is_domestic_china,
        physical_incompatible=_physical_summary_incompatible(physical_constraint_summary),
        physical_constraint_summary=physical_constraint_summary,
    )
    conflicts_post_fix = (
        str(parsed.get("conflicts_or_alerts") or "")
        if isinstance(parsed, dict)
        else None
    )
    result: dict[str, Any] = {
        "ok": True,
        "parsed": parsed,
        "original_parsed": original_parsed,
        "conflicts_pre_fix": conflicts_pre_fix,
        "conflicts_post_fix": conflicts_post_fix,
        "raw_physical_consistency": (
            str(original_parsed.get("physical_consistency") or "")
            if isinstance(original_parsed, dict)
            else None
        ),
        "final_physical_consistency": (
            str(parsed.get("physical_consistency") or "")
            if isinstance(parsed, dict)
            else None
        ),
        "conflict_type": (
            parsed.get("conflict_type") if isinstance(parsed, dict) else None
        ),
        "physical_override_rule": (
            parsed.get("physical_override_rule") if isinstance(parsed, dict) else None
        ),
        "conflict_override_rule": (
            parsed.get("conflict_override_rule") if isinstance(parsed, dict) else None
        ),
        "reliability_verdict": (
            parsed.get("reliability_verdict") if isinstance(parsed, dict) else None
        ),
        "unreliability_score": (
            parsed.get("unreliability_score") if isinstance(parsed, dict) else None
        ),
        "alert_flag": parsed.get("alert_flag") if isinstance(parsed, dict) else None,
        "abstain_flag": parsed.get("abstain_flag") if isinstance(parsed, dict) else None,
        "postprocess_overrides": list(fixes),
    }
    if fixes:
        result["postprocess_fixes"] = fixes
    text = raw if not parsed else json.dumps(parsed, ensure_ascii=False, indent=2)
    result["text"] = text
    return result
