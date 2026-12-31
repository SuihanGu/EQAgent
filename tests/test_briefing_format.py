from eq_agent.briefing_format import format_sop_briefing, format_tri_section


def test_format_sop_briefing_renders_tri_and_wiki():
    wiki = {
        "text": "数据源：List of earthquakes in X",
        "rows": [{"date": "2020", "magnitude": 6.0, "deaths": "0", "location": "Y"}],
        "scope": "country_matched",
        "source_title": "List of earthquakes in X",
    }
    building = {"text": "GEM 建筑：命中 10 条记录", "n": 10}
    news = {
        "text": "新闻",
        "raw": {
            "results": [
                {
                    "title": "T",
                    "content": "C",
                    "url": "https://example.com",
                    "_relevance_score": 5,
                }
            ]
        },
    }
    pager = {"text": "PAGER alertlevel=green"}
    tri = {
        "parsed": {
            "physical_consistency": "相容",
            "historical_consistency": "相容",
            "official_consistency": "相容",
            "conflicts_or_alerts": "",
            "realtime_report_credibility_0_100": 80,
            "confidence_0_100": 85,
            "rationale": "理由【后处理修正】x",
        },
        "postprocess_fixes": ["scores: 置信度下限"],
    }
    md = format_sop_briefing(
        location="X",
        magnitude=7.0,
        epicenter_lat=1.0,
        epicenter_lon=2.0,
        radius_km=50,
        wiki=wiki,
        building=building,
        news=news,
        pager=pager,
        tri=tri,
        is_domestic_china=False,
    )
    assert "# 地震灾情研判简报" in md
    assert "官方基准（USGS/PAGER）" in md
    assert "**综合置信度**：**85 / 100**" in md
    assert "List of earthquakes in X" in md
    assert "系统校正" in md


def test_format_tri_section_parses_json_text_fallback():
    tri = {
        "text": '{"physical_consistency": "相容", "confidence_0_100": 90}',
    }
    out = format_tri_section(tri)
    assert "相容" in out
    assert "90 / 100" in out


def test_format_tri_section_handles_empty():
    assert format_tri_section({}) == "（三方对齐未执行）"
