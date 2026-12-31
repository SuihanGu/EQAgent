import json

from eq_agent import geo_aliases as ga


def test_turkey_event_own_terms_not_treated_as_noise():
    noise = ga.noise_terms_for("Kahramanmaras Turkey Syria earthquake", "2023 Turkey earthquake")
    assert "turkey" not in noise
    assert "malatya" not in noise
    assert "chile" in noise
    assert "japan" in noise


def test_other_events_penalize_turkey_terms():
    noise = ga.noise_terms_for("福州", "2023年福建地震")
    assert "turkey" in noise
    assert "japan" in noise


def test_expand_location_tokens_uses_province_and_country_aliases():
    tokens = ga.expand_location_tokens("青海", "")
    assert "qinghai" in tokens
    assert "德令哈" in tokens

    tokens = ga.expand_location_tokens("智利北部", "")
    assert "calama" in tokens
    assert "antofagasta" in tokens

    tokens = ga.expand_location_tokens("汕头南澳海域", "")
    assert "guangdong" in tokens
    assert "南澳" in tokens


def test_wiki_titles_and_matching_for_usa():
    titles = ga.wiki_titles_for_country("USA")
    assert "List of earthquakes in the United States" in titles
    assert ga.title_matches_country("List of earthquakes in the United States", "USA")
    assert not ga.title_matches_country("List of earthquakes in Japan", "Chile")


def test_extra_regions_from_json_config(tmp_path, monkeypatch):
    cfg = {
        "regions": [
            {
                "key": "mexico",
                "country": "Mexico",
                "names": ["mexico", "墨西哥"],
                "search_tokens": ["michoacan"],
                "wiki_titles": ["List of earthquakes in Mexico"],
            }
        ]
    }
    path = tmp_path / "geo.json"
    path.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("EQ_GEO_ALIASES_JSON", str(path))

    region = ga.match_country("Michoacan Mexico earthquake")
    assert region is not None and region.key == "mexico"
    assert "michoacan" in ga.expand_location_tokens("Michoacan Mexico", "")
    assert "List of earthquakes in Mexico" in ga.wiki_titles_for_country("Mexico")
    # 墨西哥事件的自身别名不做噪声；其他事件中则作为区域噪声
    assert "michoacan" not in ga.noise_terms_for("Michoacan Mexico", "")
    assert "michoacan" in ga.noise_terms_for("Japan earthquake", "")
