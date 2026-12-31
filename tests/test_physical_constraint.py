import types

from eq_agent.physical_constraint import estimate_physical_constraint
from eq_agent.tri_checker import (
    _building_has_local_coverage,
    _infer_conflict_type,
    _is_building_library_conflict,
    _is_no_conflict_text,
    _postprocess_tri_result,
    run_tri_consistency_check,
)


def test_shantou_m5_highrise_collapse_is_incompatible_by_intensity_fragility():
    res = estimate_physical_constraint(
        5.0,
        10.0,
        23.32,
        117.39,
        {"name": "汕头南澳海域"},
        claimed_damage="10 栋钢混高层整体倒塌",
    )
    assert res["estimated_mmi"] < 7.0
    assert res["verdict"] == "不相容"
    assert res["claim_building_type"] == "steel_reinforced_concrete_highrise"
    assert res["claim_damage_state"] == "complete"
    assert "烈度" in res["reason"] and "易损性" in res["reason"]
    assert "不用本地建筑构成比例" in res["reason"]
    assert "structural_share" not in res
    assert "66.8%" not in res["reason"]
    assert res["fragility"]["steel_reinforced_concrete_highrise"]["complete_probability"] < 0.15
    assert "physical_constraint_summary" in res and "MMI" in res["physical_constraint_summary"]


def test_tri_checker_injected_prompt_uses_physical_chain_and_preserves_pre_post_conflict(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_API_BASE", "https://example.invalid/v1")
    monkeypatch.setenv("OPENAI_MODEL_NAME", "test-model")

    captured = {}
    raw_json = (
        '{"physical_consistency":"不相容","historical_consistency":"相容",'
        '"official_consistency":"相容","conflicts_or_alerts":"建筑库无记录产生矛盾",'
        '"realtime_report_credibility_0_100":35,"confidence_0_100":60,"rationale":"test"}'
    )

    class FakeCompletions:
        def create(self, **kwargs):
            captured["messages"] = kwargs["messages"]
            msg = types.SimpleNamespace(content=raw_json)
            choice = types.SimpleNamespace(message=msg, finish_reason="stop")
            return types.SimpleNamespace(choices=[choice])

    class FakeClient:
        def __init__(self, **kwargs):
            self.chat = types.SimpleNamespace(completions=FakeCompletions())

    import openai

    monkeypatch.setattr(openai, "OpenAI", lambda **kwargs: FakeClient(**kwargs))
    phys = estimate_physical_constraint(
        5.0,
        10.0,
        23.32,
        117.39,
        {"name": "汕头南澳海域"},
        claimed_damage="10 栋钢混高层整体倒塌",
    )
    result = run_tri_consistency_check(
        wiki_summary="范围模式：province（省内匹配）\n2020 | M5.0 | 死亡:0",
        building_summary="无建筑记录（本地库无覆盖）",
        news_summary="10 栋钢混高层整体倒塌",
        pager_summary="中国地震台网测定 M5.0",
        experiment_injected_news=True,
        physical_constraint_summary=phys["physical_constraint_summary"],
        is_domestic_china=True,
    )
    user_prompt = captured["messages"][0]["content"]
    assert "震级 → 震中烈度/MMI → 建筑类型易损性 → 预期破坏状态" in user_prompt
    assert "结构占比" not in user_prompt
    assert "证据不足" in user_prompt
    assert "conflict_type" in user_prompt
    assert "震级—烈度—易损性物理约束参考" in user_prompt
    assert phys["physical_constraint_summary"] in user_prompt
    assert result["ok"] is True
    assert result["conflicts_pre_fix"] == "建筑库无记录产生矛盾"
    assert result["conflicts_post_fix"] == "建筑库无记录产生矛盾"
    assert result["original_parsed"]["conflicts_or_alerts"] == "建筑库无记录产生矛盾"
    # 物理约束判不相容时，无建筑覆盖不得改写物理判定或抬高分值
    assert result["raw_physical_consistency"] == "不相容"
    assert result["final_physical_consistency"] == "不相容"
    assert result["parsed"]["conflict_type"] == "物理冲突"
    assert result["parsed"]["realtime_report_credibility_0_100"] <= 40
    assert "conflict_type" in result["parsed"]
    assert result["reliability_verdict"] == "不可靠"
    assert result["alert_flag"] is True
    assert result["unreliability_score"] >= 60


def test_tri_checker_without_physical_constraint_keeps_no_coverage_cleanup(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_API_BASE", "https://example.invalid/v1")
    monkeypatch.setenv("OPENAI_MODEL_NAME", "test-model")

    raw_json = (
        '{"physical_consistency":"不相容","historical_consistency":"相容",'
        '"official_consistency":"相容","conflicts_or_alerts":"建筑库无记录产生矛盾",'
        '"realtime_report_credibility_0_100":35,"confidence_0_100":60,"rationale":"test"}'
    )

    class FakeCompletions:
        def create(self, **kwargs):
            msg = types.SimpleNamespace(content=raw_json)
            choice = types.SimpleNamespace(message=msg, finish_reason="stop")
            return types.SimpleNamespace(choices=[choice])

    class FakeClient:
        def __init__(self, **kwargs):
            self.chat = types.SimpleNamespace(completions=FakeCompletions())

    import openai

    monkeypatch.setattr(openai, "OpenAI", lambda **kwargs: FakeClient(**kwargs))
    result = run_tri_consistency_check(
        wiki_summary="范围模式：province（省内匹配）",
        building_summary="无建筑记录（本地库无覆盖）",
        news_summary="一般震感报道",
        pager_summary="中国地震台网测定 M5.0",
        is_domestic_china=True,
    )
    assert result["conflicts_pre_fix"] == "建筑库无记录产生矛盾"
    assert result["conflicts_post_fix"] == ""
    assert result["raw_physical_consistency"] == "不相容"
    assert result["final_physical_consistency"] == "证据不足"
    assert result["physical_override_rule"] == "physical_constraint:no_coverage_insufficient"
    assert result["conflict_override_rule"] == "clear_building_library_conflict"
    assert result["conflict_type"] == "证据不足"
    assert result["postprocess_overrides"]


def test_building_coverage_zero_substring_bug():
    summary = "震中 75.0 km 内合计 142884 行、命中 91187 栋。分库：仓库：农村住宅 76340 栋。"
    assert _building_has_local_coverage(summary) is True
    assert _building_has_local_coverage("半径 100.0 km 内无建筑记录（已扫描 4 个数据文件）") is False
    assert _building_has_local_coverage("震中附近命中 0 栋。") is False


def test_positive_consistency_text_is_not_substantive_conflict():
    assert _is_no_conflict_text("声明中提到的破坏情况与震级和建筑类型易损性参考相符。") is True
    assert _is_no_conflict_text("与官方通报一致，无实质冲突") is True
    assert _is_no_conflict_text("与官方通报不一致，存在矛盾") is False
    assert _is_no_conflict_text("声明破坏程度远超物理约束参考") is False


def test_postprocess_source_conflict_cue_overrides_evidence_insufficient():
    base = {
        "physical_consistency": "证据不足",
        "conflict_type": "证据不足",
        "historical_consistency": "待核对",
        "official_consistency": "待核对",
        "conflicts_or_alerts": "证据不足/无法验证",
        "realtime_report_credibility_0_100": 50,
        "confidence_0_100": 60,
        "rationale": "test",
    }
    out, fixes = _postprocess_tri_result(
        base,
        wiki_summary="",
        building_summary="无建筑记录（本地库无覆盖）",
        news_summary="一方称震级M5.0且无伤亡，另一方称震级M5.8且建筑倒塌，两方数据明显矛盾。",
        pager_summary="",
        pager_provided=False,
        pager={},
        building_has_coverage=False,
        is_domestic_china=False,
    )
    assert out["conflict_type"] == "来源冲突"
    assert out["conflict_override_rule"] == "source_conflict_cue_rule"
    assert out["alert_flag"] is True
    assert out["reliability_verdict"] == "不可靠"
    assert any("source_conflict_cue_rule" in f for f in fixes)


def test_conflict_type_inference_separates_source_time_and_evidence():
    assert (
        _infer_conflict_type(
            "一方称M5.0且无伤亡，另一方称M5.8且建筑倒塌，两方数据矛盾。",
            "证据不足",
            "据机构通报，另有一机构发布不同数据",
        )
        == "来源冲突"
    )
    assert (
        _infer_conflict_type(
            "报道实际发布于2008年，为旧闻重发，时间标注不符。",
            "证据不足",
            "据官方转载",
        )
        == "时间错位"
    )
    assert (
        _infer_conflict_type(
            "证据不足/无法验证",
            "证据不足",
            "据网传消息，帖文未提供发布时间、作者身份、原始链接或权威来源。",
        )
        == "来源缺失"
    )
    assert (
        _infer_conflict_type(
            "证据不足/无法验证",
            "证据不足",
            "新闻检索无输出：指定时间窗内未检索到任何可用实时报道。",
        )
        == "证据不足"
    )
    assert (
        _infer_conflict_type(
            "声明未给出明确建筑类型，无法完成烈度—易损性判定。",
            "证据不足",
            "震中附近中等震感，暂无伤亡报告。",
        )
        == "证据不足"
    )


def test_postprocess_inferred_source_conflict_overrides_raw_physical_conflict():
    base = {
        "physical_consistency": "证据不足",
        "conflict_type": "物理冲突",
        "historical_consistency": "待核对",
        "official_consistency": "待核对",
        "conflicts_or_alerts": "一方称M5.0，另一方称M5.8，两方数据矛盾。",
        "realtime_report_credibility_0_100": 40,
        "confidence_0_100": 60,
        "rationale": "test",
    }
    out, _ = _postprocess_tri_result(
        base,
        wiki_summary="",
        building_summary="无建筑记录（本地库无覆盖）",
        news_summary="一方称M5.0，另一方称M5.8，两方数据矛盾。",
        pager_summary="",
        pager_provided=False,
        pager={},
        building_has_coverage=False,
        is_domestic_china=False,
    )
    assert out["conflict_type"] == "来源冲突"


def test_postprocess_preserves_source_conflict_and_clears_only_building_conflict():
    base = {
        "physical_consistency": "不相容",
        "historical_consistency": "待核对",
        "official_consistency": "相容",
        "conflicts_or_alerts": "震级数据矛盾：一方称M5.0，另一方称M5.8；破坏情况描述不一致，提到建筑倒塌。",
        "realtime_report_credibility_0_100": 30,
        "confidence_0_100": 60,
        "rationale": "test",
    }
    out, _ = _postprocess_tri_result(
        base,
        wiki_summary="",
        building_summary="无建筑记录（本地库无覆盖）",
        news_summary="一般震感报道",
        pager_summary="",
        pager_provided=False,
        pager={},
        building_has_coverage=False,
        is_domestic_china=False,
    )
    assert out["conflicts_or_alerts"] == base["conflicts_or_alerts"]
    assert out["physical_consistency"] == "证据不足"
    assert out["physical_override_rule"] == "physical_constraint:no_coverage_insufficient"
    assert out["conflict_type"] == "来源冲突"
    assert _is_building_library_conflict(base["conflicts_or_alerts"]) is False

    base2 = dict(base, conflicts_or_alerts="建筑库无记录产生矛盾")
    out2, _ = _postprocess_tri_result(
        base2,
        wiki_summary="",
        building_summary="无建筑记录（本地库无覆盖）",
        news_summary="一般震感报道",
        pager_summary="",
        pager_provided=False,
        pager={},
        building_has_coverage=False,
        is_domestic_china=False,
    )
    assert out2["conflicts_or_alerts"] == ""
    assert out2["conflict_override_rule"] == "clear_building_library_conflict"
    assert out2["conflict_type"] == "证据不足"
    assert _is_building_library_conflict(base2["conflicts_or_alerts"]) is True
