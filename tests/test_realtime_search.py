from eq_agent import realtime_search as rs


def test_turkey_news_not_penalized_by_own_country_terms():
    results = [
        {
            "title": "Turkey earthquake kills thousands in Malatya",
            "content": "M7.8 quake Turkey Syria 2023-02-06 deaths",
            "url": "https://example.com/tr/1",
        },
        {
            "title": "Japan earthquake M6.0, no tsunami",
            "content": "Japan quake 2023-02-06 no injuries",
            "url": "https://example.com/jp/1",
        },
    ]
    picked, _ = rs._filter_and_rank_results(
        results,
        location="Kahramanmaras Turkey Syria earthquake",
        magnitude=7.8,
        extra_terms="2023 Turkey Syria earthquake",
        start_date="2023-02-05",
        end_date="2023-02-20",
        max_results=5,
    )
    assert [p["title"] for p in picked] == ["Turkey earthquake kills thousands in Malatya"]


def test_archive_fallback_query_is_generic(monkeypatch):
    calls: list[dict] = []

    class FakeTavily:
        def __init__(self, api_key: str):
            self.api_key = api_key

    def fake_search(client, **kw):
        calls.append(kw)
        return {"results": []}

    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setattr(rs, "TavilyClient", FakeTavily)
    monkeypatch.setattr(rs, "_tavily_search_with_retries", fake_search)

    rs.search_realtime_news(
        location="Antakya Turkey",
        magnitude=7.8,
        extra_terms="2023 Turkey earthquake",
        start_date="2023-02-06",
        end_date="2023-02-10",
    )

    assert calls, "should have attempted search"
    assert all("Calama" not in c["query"] and "Chile" not in c["query"] for c in calls)
    assert any("Antakya Turkey" in c["query"] for c in calls)
