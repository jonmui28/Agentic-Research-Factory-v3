import json

import pytest

from research_factory import check_design, scientific_verification
from research_factory.model_roles import save_role_record


@pytest.fixture
def reviewed_design(tmp_path):
    path = tmp_path / "design.json"
    save_role_record(path, {"status": "ready_for_review", "design": {
        "methods": ["Mean"], "primary_metric": "Observed mean", "measurement_budget": 1,
        "controls": ["Report mean_value for nonempty rows."], "stopping_rule": "Finish one analysis."},
        "review": {"verdict": "ready", "findings": ["Use all valid rows."]}})
    return path


@pytest.mark.parametrize("independent_value,confirmed", [(3, True), (4, False)])
def test_only_independently_corroborated_answers_become_a_suite(reviewed_design, monkeypatch,
                                                                  independent_value, confirmed):
    def invoke(role, payload, trace):
        trace["role_id"] = role
        if role == "scientific_check_reviewer":
            return {"checks": [{"id": "mean", "rows": [["2"], ["4"]], "purpose": "Use both rows",
                                "expected": [{"key": "mean_value", "value": 3}, {"key": "meets_limit", "value": 1}],
                                "absent": []}],
                    "limitations": []}
        assert role == "scientific_check_calculator"
        assert payload["fixtures"] == [{"id": "mean", "rows": [["2"], ["4"]]}]
        return {"results": [{"id": "mean", "observations": [{"key": "mean_value", "value": independent_value},
                                                            {"key": "meets_limit", "value": 1}],
                             "absent": [], "reasoning": "Calculate the mean independently."}]}

    monkeypatch.setattr(check_design, "invoke_role", invoke)
    folder = reviewed_design.parent / "checks"
    suite = check_design.draft_suite(reviewed_design, "One number per row.", ["value"], folder,
                                    metric_tolerances={"mean_value": 0.001})
    audit = json.loads((folder / "check-design.json").read_bytes())
    if confirmed:
        spec = scientific_verification.specification(suite, "primary.csv")
        assert spec["suite"]["schema_version"] == 2
        assert spec["suite"]["cases"][0]["expected"] == {"mean_value": 3, "meets_limit": 1}
        assert spec["suite"]["cases"][0]["tolerances"] == {"mean_value": 0.001}
        assert spec["design_sha256"] == audit["design_sha256"]
        (folder / "fixture-mean.csv").write_text("value\n5\n", encoding="utf-8")
        with pytest.raises(ValueError, match="differ from the independently checked files"):
            scientific_verification.specification(suite, "primary.csv")
    else:
        assert suite is None and not list(folder.glob("*.csv"))
        assert audit["checks"][0]["disagreements"] == ["mean_value"]


def test_check_design_rejects_an_unreviewed_plan(reviewed_design, monkeypatch):
    save_role_record(reviewed_design, {"status": "needs_revision"})
    monkeypatch.setattr(check_design, "invoke_role", lambda *args: pytest.fail("Called on an unreviewed design"))
    with pytest.raises(ValueError, match="reviewed design"):
        check_design.draft_suite(reviewed_design, "One number per row.", ["value"], reviewed_design.parent / "checks")
