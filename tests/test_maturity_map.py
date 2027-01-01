import json
from pathlib import Path

import pytest

from research_factory.cli import build_parser
from research_factory.maturity_map import evidence_map
from research_factory.planning import read_request


PILOT = Path(__file__).resolve().parents[1] / "studies" / "maturity-injury"


def test_pilot_request():
    request = read_request(PILOT / "request.json")
    assert "menarche" in request.question
    assert request.constraints


def test_cli_counts_shared_cohorts_per_comparison(capsys):
    args = build_parser().parse_args(["maturity-map", str(PILOT / "example.csv")])
    assert args.handler(args) == 0
    result = json.loads(capsys.readouterr().out)
    comparisons = result["comparisons"]
    bone = comparisons["bone_phv"]
    assert bone["reports"] == 2
    assert bone["cohorts"] == bone["direct_cohorts"] == 1
    assert bone["indirect_only_cohorts"] == 0
    assert {row["locator"] for row in bone["sources"]} == {"Table 2", "Figure 1"}
    assert comparisons["interval_vs_before"]["indirect_only_cohorts"] == 1
    assert comparisons["interval_vs_after"]["cohorts"] == 0
    assert comparisons["ligament_menarche"]["cohorts"] == 0
    assert [row["report_id"] for row in result["pending"]] == ["example-C"]


@pytest.mark.parametrize("invalid", ["wrong_key", " ", "bone_phv,extra"])
def test_bad_comparison_or_row_fails_with_location(tmp_path, invalid):
    register = tmp_path / "records.csv"
    example = (PILOT / "example.csv").read_text(encoding="utf-8")
    register.write_text(example.replace("bone_phv", invalid, 1), encoding="utf-8")
    with pytest.raises(ValueError, match="Line 2"):
        evidence_map(register)
