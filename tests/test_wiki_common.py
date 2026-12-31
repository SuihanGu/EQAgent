import pandas as pd

from eq_agent import wiki_common as wc


def test_parse_deaths_label_distinguishes_zero_unknown_number():
    assert wc.parse_deaths_label("0") == "0"
    assert wc.parse_deaths_label("–") == "0"
    assert wc.parse_deaths_label("Unknown") == "Unknown"
    assert wc.parse_deaths_label(None) == "Unknown"
    assert wc.parse_deaths_label("617") == "617"


def test_parse_magnitude():
    assert wc.parse_magnitude("7.1 Mw") == 7.1
    assert wc.parse_magnitude("") is None
    assert wc.parse_magnitude(None) is None


def test_pick_columns_matches_fuzzy_headers():
    df = pd.DataFrame(
        {
            "Date": ["2023-01-01"],
            "Location": ["Near X"],
            "Magnitude (Mw)": ["7.1"],
            "Deaths": ["12"],
            "Notes": ["Damage"],
        }
    )
    mapping = wc.pick_columns(wc.flatten_columns(df))
    assert mapping is not None
    assert mapping["mag"] == "Magnitude (Mw)"
    assert mapping["deaths"] == "Deaths"
    assert mapping["notes"] == "Notes"

    merged = wc.merge_usable_tables([df])
    assert len(merged) == 1
    assert merged.loc[0, "magnitude"] == 7.1
    assert merged.loc[0, "deaths_label"] == "12"


def test_merge_usable_tables_skips_tables_without_magnitude():
    df = pd.DataFrame({"Foo": [1], "Bar": [2]})
    merged = wc.merge_usable_tables([df])
    assert merged.empty
