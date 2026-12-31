from eq_agent.tri_checker import (
    _historical_consistency_label,
    _postprocess_tri_result,
    _resolve_pager_context,
    _wiki_anchor_context,
)


def _base_parsed(**overrides):
    parsed = {
        "physical_consistency": "相容",
        "historical_consistency": "相容",
        "official_consistency": "相容",
        "conflicts_or_alerts": "",
        "realtime_report_credibility_0_100": 60,
        "confidence_0_100": 60,
        "rationale": "",
    }
    parsed.update(overrides)
    return parsed


def test_pager_green_floor_and_official_rewrite():
    parsed = _base_parsed(
        official_consistency="未提供官方 PAGER 摘要",
        realtime_report_credibility_0_100=40,
        confidence_0_100=50,
        rationale="USGS/PAGER 未提供。",
    )
    out, fixes = _postprocess_tri_result(
        parsed,
        wiki_summary="数据源：List of earthquakes in Chile\n范围模式：country_matched\n2020 | M7.0 | 死亡:0 | X",
        building_summary="GEM 建筑：命中 3 条记录",
        news_summary="智利北部地震，无人员伤亡报告（no fatalities）",
        pager_summary="USGS/PAGER 警报等级（alertlevel）：green",
        pager_provided=True,
        pager={"alertlevel": "green"},
        building_has_coverage=True,
        is_domestic_china=False,
    )
    assert out is not None
    assert out["confidence_0_100"] >= 85
    assert out["realtime_report_credibility_0_100"] >= 80
    assert "相容" in out["official_consistency"]
    assert any("official_consistency" in f for f in fixes)


def test_no_building_coverage_not_incompatible():
    parsed = _base_parsed(
        physical_consistency="不相容（缺少建筑记录）",
        conflicts_or_alerts="建筑库无记录产生矛盾",
        rationale="建筑库无记录。",
    )
    out, fixes = _postprocess_tri_result(
        parsed,
        wiki_summary="范围模式：country_matched\n2020 | M7.0 | 死亡:0 | X",
        building_summary="无建筑记录（本地库无覆盖）",
        news_summary="轻微震动，无伤亡",
        pager_summary="",
        pager_provided=False,
        pager={},
        building_has_coverage=False,
        is_domestic_china=False,
    )
    assert out is not None
    assert "不相容" not in out["physical_consistency"]
    assert out["conflicts_or_alerts"] == ""
    assert any("physical_consistency" in f for f in fixes)


def test_domestic_official_uses_cenc_and_drops_pager_rationale():
    parsed = _base_parsed(
        official_consistency="未提供官方 PAGER 摘要",
        rationale="USGS/PAGER 未提供。PAGER 无数据。",
    )
    out, _ = _postprocess_tri_result(
        parsed,
        wiki_summary="范围模式：province（省内匹配）\n2020 | M5.0 | 死亡:0 | 汕头",
        building_summary="本地建筑库命中 5 条",
        news_summary="暂无人员伤亡",
        pager_summary="CENC 测定 M5.0",
        pager_provided=True,
        pager={},
        building_has_coverage=True,
        is_domestic_china=True,
    )
    assert out is not None
    assert "CENC" in out["official_consistency"]
    assert "PAGER" not in out["rationale"]


def test_resolve_pager_context_uses_meta_and_text():
    provided, pager, _ = _resolve_pager_context(
        "anything", {"has_pager": True, "pager": {"alertlevel": "green"}}
    )
    assert provided
    assert pager["alertlevel"] == "green"

    provided2, _, _ = _resolve_pager_context("USGS/PAGER：未发现 PAGER 产品", {})
    assert not provided2


def test_wiki_anchor_context_and_historical_label():
    summary = "数据源：List of earthquakes in Chile\n范围模式：country_matched"
    assert _wiki_anchor_context(summary) == "country_relevant"
    label = _historical_consistency_label(summary, "轻微震动，无人员伤亡")
    assert label is not None and label.startswith("相容")

    missing = "未解析到「X」国家级地震列表维基页面"
    assert _wiki_anchor_context(missing) == "country_missing"
    label2 = _historical_consistency_label(missing, "轻微震动，无人员伤亡")
    assert label2 is not None and "无法对齐" in label2
