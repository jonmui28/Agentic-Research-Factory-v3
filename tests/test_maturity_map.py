import json
import subprocess
import sys
from pathlib import Path

import pytest

from research_factory.planning import read_request


PILOT = Path(__file__).resolve().parents[1] / "studies" / "maturity-injury"


def test_pilot_request():
    request = read_request(PILOT / "request.json")
    assert "menarche" in request.question
    assert request.constraints


def run_map(register):
    return subprocess.run([sys.executable, str(PILOT / "evidence_map.py"), str(register)],
                          capture_output=True, text=True)


def test_cli_counts_shared_cohorts_per_comparison():
    output = run_map(PILOT / "example.csv")
    assert output.returncode == 0, output.stderr
    result = json.loads(output.stdout)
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
    output = run_map(register)
    assert output.returncode != 0
    assert "Line 2" in output.stderr
