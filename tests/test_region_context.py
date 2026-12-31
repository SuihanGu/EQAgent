from eq_agent.region_context import (
    build_china_news_extra,
    is_domestic_china,
    parse_event_date_window,
)


def test_domestic_by_coordinate_box():
    profile = is_domestic_china(epicenter_lat=31.0, epicenter_lon=103.0, location="")
    assert profile.is_domestic_china


def test_overseas_marker_overrides_coordinate():
    profile = is_domestic_china(epicenter_lat=23.0, epicenter_lon=120.0, location="Philippines")
    assert not profile.is_domestic_china


def test_global_mode_forces_overseas():
    profile = is_domestic_china(
        epicenter_lat=31.0, epicenter_lon=103.0, location="Sichuan", wiki_mode="global"
    )
    assert not profile.is_domestic_china
    assert profile.reason == "wiki_mode=global"


def test_stub_mode_uses_location_markers():
    assert (
        is_domestic_china(
            epicenter_lat=0.0,
            epicenter_lon=0.0,
            location="日本本州东部近海",
            wiki_mode="stub",
        ).is_domestic_china
        is False
    )
    assert (
        is_domestic_china(
            epicenter_lat=0.0, epicenter_lon=0.0, location="云南", wiki_mode="stub"
        ).is_domestic_china
        is True
    )


def test_parse_event_date_window():
    assert parse_event_date_window("2023年10月23日03时20分") == ("2023-10-22", "2023-10-24")
    assert parse_event_date_window("") == (None, None)


def test_build_china_news_extra_contains_core_terms():
    text = build_china_news_extra(location="汕头", magnitude=5.0)
    assert "中国地震台网" in text
    assert "M5.0" in text
