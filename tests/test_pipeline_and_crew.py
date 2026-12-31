import os

from eq_agent import crew_runner
from eq_agent import pipeline
from eq_agent.region_context import RegionProfile


def test_pager_meta_from_tool_output():
    meta = pipeline.pager_meta_from_tool_output(
        {
            "ok": True,
            "has_pager": True,
            "pager": {"alertlevel": "green"},
            "event": {"id": "x"},
            "domestic_china": False,
            "has_cenc_baseline": False,
        }
    )
    assert meta["has_pager"] is True
    assert meta["pager"]["alertlevel"] == "green"


def test_gem_prefetch_does_not_mutate_env(tmp_path, monkeypatch):
    csv_path = tmp_path / "gem.csv"
    csv_path.write_text("structure_type,lat,lon\nRC,1,2\n", encoding="utf-8")
    monkeypatch.delenv("EQ_BUILDINGS_GEM_CSV", raising=False)
    monkeypatch.setattr(
        pipeline,
        "fetch_gem_country_csv",
        lambda **kw: {"ok": True, "extracted_csv": str(csv_path)},
    )
    seen: dict = {}

    def fake_get_gem(**kw):
        seen.update(kw)
        return {"ok": True, "n": 1, "text": "GEM 建筑：命中 1 条"}

    monkeypatch.setattr(pipeline, "get_gem_building_data", fake_get_gem)
    raw: dict = {}
    bld = pipeline._resolve_building_data(
        src="gem",
        epicenter_lat=1.0,
        epicenter_lon=2.0,
        radius_km=10.0,
        region=RegionProfile(False, "test"),
        raw=raw,
        gem_auto_fetch=True,
        gem_country="Chile",
        country_hint="Chile",
        gem_tag=None,
    )
    assert bld["ok"] is True
    assert seen["csv_path"] == str(csv_path)
    assert "EQ_BUILDINGS_GEM_CSV" not in os.environ


def test_pipeline_ablation_disables_sources_and_tri_checker(monkeypatch):
    def _boom(**kw):
        raise AssertionError("ablation should not call disabled source")

    monkeypatch.setattr(pipeline, "is_domestic_china", lambda **kw: RegionProfile(False, "test"))
    monkeypatch.setattr(pipeline, "get_wiki_history_impact", _boom)
    monkeypatch.setattr(pipeline, "get_wiki_history_impact_global", _boom)
    monkeypatch.setattr(pipeline, "search_realtime_news", _boom)
    monkeypatch.setattr(pipeline, "get_usgs_pager_summary", _boom)
    monkeypatch.setattr(pipeline, "run_tri_consistency_check", _boom)
    monkeypatch.setattr(pipeline, "_resolve_building_data", _boom)

    md, raw = pipeline.run_eq_pipeline(
        location="X",
        magnitude=5.0,
        epicenter_lat=1.0,
        epicenter_lon=2.0,
        radius_km=10.0,
        raw_markdown=True,
        disabled_sources={"wiki", "building", "news", "pager"},
        use_tri_checker=False,
    )
    assert raw["ablation"]["disabled_sources"] == ["building", "news", "pager", "wiki"]
    assert raw["ablation"]["use_tri_checker"] is False
    for key in ("wiki", "building", "news", "pager", "tri"):
        assert raw[key].get("disabled") is True
    assert "消融条件" in md


def test_autonomous_skips_deterministic_pipeline(monkeypatch):
    called = {"pipeline": 0, "crew": 0}

    def fake_pipeline(**kw):
        called["pipeline"] += 1
        return "md", {}

    class FakeCrew:
        def kickoff(self):
            return "crew result"

    def fake_build_crew(**kw):
        called["crew"] += 1
        return FakeCrew()

    monkeypatch.setattr(crew_runner, "run_eq_pipeline", fake_pipeline)
    monkeypatch.setattr(crew_runner, "build_crew", fake_build_crew)

    text, raw = crew_runner.run_eq_briefing(
        autonomous=True,
        scenario_text="s",
        location="X",
        magnitude=6.0,
        lat=1.0,
        lon=2.0,
        radius=10.0,
    )
    assert called == {"pipeline": 0, "crew": 1}
    assert text.strip() == "crew result"
    assert raw is None

    text2, raw2 = crew_runner.run_eq_briefing(
        autonomous=False,
        scenario_text="s",
        location="X",
        magnitude=6.0,
        lat=1.0,
        lon=2.0,
        radius=10.0,
    )
    assert called == {"pipeline": 1, "crew": 1}
    assert text2 == "md"
