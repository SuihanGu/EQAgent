from eq_agent.presets import SCENARIO_NANAO_20231023
from eq_agent.sop_cli import build_arg_parser, pipeline_kwargs_from_args


def test_shared_parser_defaults_and_crew_flags():
    parser = build_arg_parser(
        defaults={"location": SCENARIO_NANAO_20231023["location"], "radius": 75.0},
        include_crew_flags=True,
    )
    args = parser.parse_args([])
    assert args.location == SCENARIO_NANAO_20231023["location"]
    assert args.radius == 75.0
    assert args.autonomous is False
    assert args.scenario_title == ""
    assert args.quiet is False


def test_depth_alias_and_output_md_alias(tmp_path):
    parser = build_arg_parser()
    out = tmp_path / "o.md"
    args = parser.parse_args(["--depth", "12", "--output-md", str(out)])
    assert args.depth_km == 12.0
    assert args.output == out


def test_global_mode_defaults_building_source_to_auto():
    parser = build_arg_parser()
    args = parser.parse_args(
        ["--location", "Mindanao", "--wiki-mode", "global", "--country-hint", "Philippines"]
    )
    kw = pipeline_kwargs_from_args(args)
    assert kw["building_source"] == "auto"
    assert kw["wiki_mode"] == "global"


def test_ridgecrest_preset_overrides_inputs():
    parser = build_arg_parser()
    args = parser.parse_args(["--ridgecrest-m71"])
    kw = pipeline_kwargs_from_args(args)
    assert kw["location"] == "Ridgecrest California"
    assert kw["magnitude"] == 7.1
    assert kw["wiki_mode"] == "stub"
    assert kw["building_source"] == "osm"
