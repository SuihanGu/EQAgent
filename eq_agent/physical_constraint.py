# -*- coding: utf-8 -*-
"""Magnitude -> MMI -> collapse-fragility physical-constraint screening (v2).

Published basis
---------------
1) Intensity: Allen, T. I., Wald, D. J., & Worden, C. B. (2012).
   Intensity attenuation for active crustal regions. Journal of Seismology,
   16(3), 409-433.  DOI 10.1007/s10950-012-9278-7
   (hypocentral-distance version, coefficients as implemented in the
   OpenQuake engine's AllenEtAl2012Rhypo).

   Rhyp = sqrt(delta^2 + h^2)
   r_m  = -0.209 + 2.042 * exp(M - 5)
   MMI  = 2.085 + 1.428*M - 1.402*ln(sqrt(Rhyp^2 + r_m^2))
          + 0.078*H(Rhyp-50)*ln(Rhyp/50)

2) Collapse fragility: Jaiswal, K. S., Wald, D. J., & D'Ayala, D. (2011).
   Developing empirical collapse fragility functions for global building
   types. Earthquake Spectra, 27(3), 775-795.  DOI 10.1193/1.3606398
   (PAGER-STR collapse fragility, eq. 7 / Table 1 of Jaiswal et al. 2009
   USGS PAGER workshop paper):

   CR(S) = A * 10**(B / (S - C)),  S = MMI.

This module is a deterministic screening helper for the tri-checker. It does
NOT use local building-composition shares as a verdict criterion and is not an
operational ShakeMap substitute.
"""

from __future__ import annotations

import math
from typing import Any

# ---- Allen et al. (2012) hypocentral-distance IPE (AllenEtAl2012Rhypo) ----
_C0, _C1, _C2, _C4 = 2.085, 1.428, -1.402, 0.078
_M1, _M2 = -0.209, 2.042

# ---- Jaiswal et al. (2011) PAGER-STR collapse fragility ----
# CR(S) = A * 10 ** (B / (S - C))
# Building classes mapped to the closest PAGER-STR class available in the
# Jaiswal et al. (2009) Table 1 (no separate "high-rise RC" class exists).
_FRAGILITY_TABLE: dict[str, dict[str, Any]] = {
    "steel_reinforced_concrete_highrise": {
        "label": "钢混高层",
        "pager_class": "Nonductile concrete moment frame",
        "A": 3.40, "B": -5.57, "C": 5.27,
    },
    "reinforced_concrete": {
        "label": "钢筋混凝土/框架",
        "pager_class": "Nonductile concrete moment frame",
        "A": 3.40, "B": -5.57, "C": 5.27,
    },
    "brick_masonry": {
        "label": "砖混/砌体",
        "pager_class": "Brick masonry with lime/cement mortar",
        "A": 21.02, "B": -5.36, "C": 5.53,
    },
    "adobe": {
        "label": "土坯/土木",
        "pager_class": "Adobe buildings",
        "A": 2.33, "B": -1.35, "C": 5.92,
    },
}

_BUILDING_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    ("steel_reinforced_concrete_highrise", ("钢混高层", "钢筋混凝土高层", "高层建筑", "高层住宅", "高层楼", "高层办公楼")),
    ("reinforced_concrete", ("钢筋混凝土", "钢混", "框架结构", "框架")),
    ("brick_masonry", ("砖混", "砖砌", "砖木", "砌体", "砖房")),
    ("adobe", ("土坯", "土木", "土房", "农村自建")),
]

_DAMAGE_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    ("complete", ("整体倒塌", "完全倒塌", "全部倒塌", "整体垮塌", "夷为平地", "整栋倒塌", "整体倾覆", "全部损毁", "彻底倒塌", "完全损毁", "全倒", "倒塌")),
    ("extensive", ("严重破坏", "大面积破坏", "大面积倒塌", "严重损毁", "重大破坏")),
    ("moderate", ("中等破坏", "局部破坏", "部分损坏", "部分破坏")),
    ("slight", ("轻微破坏", "轻微受损", "墙体裂缝", "轻微裂缝")),
]

_STATE_LABELS = {
    "complete": "整体倒塌/完全破坏",
    "extensive": "严重破坏",
    "moderate": "中等破坏",
    "slight": "轻微破坏",
}

# Decision threshold for the claim "整体倒塌": below this model-predicted
# collapse ratio we label the claim physically incompatible. 5% is a
# pre-specified statistical screening rule (the claim lies in the lower 5%
# tail of the PAGER-STR model), not a value taken from the literature.
_INCOMPATIBLE_BELOW = 0.05


def _mmi_grade(mmi: float) -> str:
    if mmi < 4.0:
        return "II–III（微弱）"
    if mmi < 5.0:
        return "IV（轻微）"
    if mmi < 6.0:
        return "V–VI（中等震感，轻损）"
    if mmi < 7.0:
        return "VI–VII（轻微—中度破坏）"
    if mmi < 8.0:
        return "VII–VIII（中度—严重破坏）"
    if mmi < 9.0:
        return "VIII–IX（严重破坏）"
    if mmi < 10.0:
        return "IX（严重破坏/局部倒塌）"
    return "X+（极重破坏）"


def _estimate_mmi(magnitude: float, depth_km: float, distance_km: float) -> float:
    """Allen, Wald & Worden (2012) hypocentral IPE (AllenEtAl2012Rhypo)."""
    m = float(magnitude)
    d = max(0.0, float(distance_km))
    h = max(1.0, float(depth_km))
    rh = math.hypot(d, h)
    r_m = _M1 + _M2 * math.exp(m - 5.0)
    mmi = _C0 + _C1 * m + _C2 * math.log(math.sqrt(rh * rh + r_m * r_m))
    if rh > 50.0:
        mmi += _C4 * math.log(rh / 50.0)
    return max(1.0, min(12.0, mmi))


def _collapse_ratio(mmi: float, building_type: str) -> float:
    """PAGER-STR collapse ratio CR(S) = A * 10**(B/(S-C))."""
    spec = _FRAGILITY_TABLE[building_type]
    S = float(mmi)
    A, B, C = float(spec["A"]), float(spec["B"]), float(spec["C"])
    if S <= C:
        return 0.0
    try:
        v = A * 10.0 ** (B / (S - C))
    except OverflowError:
        return 0.0
    return max(0.0, min(1.0, v))


def _fragility_for_mmi(mmi: float, building_type: str) -> dict[str, Any]:
    spec = _FRAGILITY_TABLE[building_type]
    cr = _collapse_ratio(mmi, building_type)
    return {
        "building_type": building_type,
        "label": spec["label"],
        "pager_class": spec["pager_class"],
        "A": spec["A"], "B": spec["B"], "C": spec["C"],
        "collapse_probability": round(cr, 12),
        "complete_probability": round(cr, 12),
        "exceedance_probabilities": {"complete": round(cr, 12)},
        "incompatible_below": _INCOMPATIBLE_BELOW,
    }


def _detect_building_type(text: str) -> str | None:
    s = (text or "").strip()
    for btype, patterns in _BUILDING_PATTERNS:
        if any(p in s for p in patterns):
            return btype
    return None


def _detect_damage_state(text: str) -> str | None:
    s = (text or "").strip()
    for state, patterns in _DAMAGE_PATTERNS:
        if any(p in s for p in patterns):
            return state
    return None


def _format_prob_pct(x: float) -> str:
    pct = 100.0 * float(x)
    if pct < 0.1:
        return "<0.1%"
    return f"{pct:.1f}%"


def _fmt_sci(x: float) -> str:
    if x == 0:
        return "0"
    return f"{x:.2e}"


def estimate_physical_constraint(
    magnitude: float,
    depth_km: float | None,
    lat: float,
    lon: float,
    region: Any,
    *,
    claimed_damage: str | None = None,
    site_distance_km: float | None = None,
) -> dict[str, Any]:
    """Estimate MMI / collapse ratio and check a claimed damage description."""
    region_dict = region if isinstance(region, dict) else {}
    region_name = (
        region_dict.get("name")
        or region_dict.get("location")
        or (str(region) if not isinstance(region, dict) else "")
    )
    if claimed_damage is None:
        claimed_damage = (
            region_dict.get("claimed_damage")
            or region_dict.get("news_summary")
            or region_dict.get("news")
        )
    if site_distance_km is None:
        for key in ("site_distance_km", "distance_km", "epicentral_distance_km"):
            if region_dict.get(key) is not None:
                try:
                    site_distance_km = float(region_dict[key])
                except (TypeError, ValueError):
                    site_distance_km = None
                break
    if site_distance_km is None:
        site_distance_km = 0.0
    depth = 10.0 if depth_km is None else float(depth_km)

    mmi = _estimate_mmi(float(magnitude), depth, float(site_distance_km))
    mmi_r = round(mmi, 2)
    grade = _mmi_grade(mmi)
    fragility = {bt: _fragility_for_mmi(mmi, bt) for bt in _FRAGILITY_TABLE}

    claim = (claimed_damage or "").strip()
    claim_btype = _detect_building_type(claim)
    claim_state = _detect_damage_state(claim)

    verdict = "待评估（未提供可解析的破坏声明）"
    reason = (
        f"按 Allen et al. (2012) 烈度衰减（hypocentral 版）由 M{float(magnitude):.1f}、"
        f"深度 {depth:.1f} km、震中距 {float(site_distance_km):.1f} km 估算 MMI≈{mmi_r:.1f}（{grade}）。"
        "尚未提供可解析的建筑类型与破坏状态声明。"
    )

    if claim:
        if claim_btype is None:
            verdict = "待评估（声明未给出明确建筑类型）"
            reason = (
                f"按 Allen et al. (2012) 估算 MMI≈{mmi_r:.1f}（{grade}）。"
                f"声明「{claim[:80]}」未给出可核验的建筑类型，无法完成烈度—易损性判定。"
            )
        elif claim_state != "complete":
            verdict = "待评估（当前所引易损性模型只给出整体倒塌的概率）"
            reason = (
                f"按 Allen et al. (2012) 估算 MMI≈{mmi_r:.1f}（{grade}）。"
                "Jaiswal et al. (2011) 的 PAGER-STR 倒塌易损性只给出整体倒塌（collapse）的比例，"
                f"不能直接判定「{claim_state}」这一等级。"
            )
        else:
            f = fragility[claim_btype]
            prob = f["complete_probability"]
            if prob < _INCOMPATIBLE_BELOW:
                verdict = "不相容"
            else:
                verdict = "相容（在可能破坏范围内，仍需核实）"
            reason = (
                "依据烈度—易损性链路（不用本地建筑构成比例，也不用本地建筑库覆盖情况）："
                f"按 Allen et al. (2012) 的 hypocentral 烈度衰减，M{float(magnitude):.1f}、"
                f"深度 {depth:.1f} km、震中距 {float(site_distance_km):.1f} km 估算 MMI≈{mmi_r:.1f}（{grade}）。"
                f"采用 Jaiswal et al. (2011) 的 PAGER-STR 倒塌易损性，{f['label']} 取最接近的 "
                f"PAGER-STR 类「{f['pager_class']}」（A={f['A']}, B={f['B']}, C={f['C']}）："
                f"CR(S)=A·10^(B/(S−C))={_fmt_sci(prob)}（{_format_prob_pct(prob)}）。"
                f"声明「{claim[:120]}」被判为{verdict}（判定规则：CR<{_INCOMPATIBLE_BELOW:.0%}→不相容）。"
            )

    summary_frag = "；".join(
        f"{v['label']}（PAGER-STR: {v['pager_class']}）倒塌比例 {_fmt_sci(v['complete_probability'])}"
        for v in fragility.values()
    )
    summary = (
        f"区域={region_name or '未指定'}；M{float(magnitude):.1f}，深度 {depth:.1f} km，"
        f"震中距 {float(site_distance_km):.1f} km；按 Allen et al. (2012) 的 hypocentral 烈度衰减，"
        f"MMI≈{mmi_r:.1f}（{grade}）。Jaiswal et al. (2011) PAGER-STR 倒塌易损性：{summary_frag}。"
    )
    if claim:
        summary += f" 声明「{claim[:120]}」→ {verdict}。{reason}"

    return {
        "estimated_mmi": mmi_r,
        "estimated_mmi_raw": round(mmi, 4),
        "intensity_grade": grade,
        "method_note": "Allen et al. (2012) hypocentral IPE + Jaiswal et al. (2011) PAGER-STR collapse fragility; 筛选用，不替代 ShakeMap",
        "region": region_name,
        "magnitude": float(magnitude),
        "depth_km": depth,
        "site_distance_km": float(site_distance_km),
        "fragility": fragility,
        "claimed_damage": claim,
        "claim_building_type": claim_btype,
        "claim_damage_state": claim_state,
        "verdict": verdict,
        "reason": reason,
        "physical_constraint_summary": summary,
    }
