import json

from research_factory import scientific_verification_worker as worker


def test_worker_executes_fixtures_before_allowing_primary_result(tmp_path):
    (tmp_path / "compute.py").write_text(
        "import sys, json\n"
        "from pathlib import Path\n"
        "request = json.loads(Path(sys.argv[1]).read_bytes())\n"
        "count = int(Path(request['inputs']['data_file']).read_text())\n"
        "Path(sys.argv[2]).write_text(json.dumps({'schema_version': 1, 'measurement_id': request['measurement_id'], "
        "'observations': {'count': count}}))\n", encoding="utf-8")
    request = tmp_path / "request.json"
    request.write_text(json.dumps({"measurement_id": "test", "inputs": {"data_file": "primary.csv"}}),
                       encoding="utf-8")
    (tmp_path / "fixture.csv").write_text("5", encoding="utf-8")
    suite = tmp_path / "verification-suite.json"
    spec = {"timeout_seconds": 5, "cases": [{"id": "control", "data": "fixture.csv",
                                               "expected": {"count": 5}, "abs_tol": 0, "absent": ["count"]}]}
    suite.write_text(json.dumps(spec), encoding="utf-8")
    output = tmp_path / "results.json"
    worker.main(request, output)
    failure = json.loads(output.read_bytes())
    assert "observations" not in failure
    assert failure["scientific_verification"] == {"status": "failed", "cases": [
        {"id": "control", "issues": [{"metric": "count", "reason": "must_be_omitted"}]},
    ]}
    spec["cases"][0]["absent"] = []
    suite.write_text(json.dumps(spec), encoding="utf-8")
    (tmp_path / "primary.csv").write_text("13", encoding="utf-8")
    worker.main(request, output)
    success = json.loads(output.read_bytes())
    assert success["observations"] == {"count": 13}
    assert success["scientific_verification"] == {"status": "passed", "cases": [{"id": "control", "issues": []}]}


def test_per_metric_precision_keeps_a_reversed_verdict_exact(tmp_path, monkeypatch):
    result = {"observations": {"rate": 0.30000001, "meets_limit": 0, "count": 4}}
    monkeypatch.setattr(worker, "run_program", lambda *args: (result, None))
    suite = {"timeout_seconds": 5, "cases": [{"id": "edge", "data": "fixture.csv",
        "expected": {"rate": 0.3, "meets_limit": 1, "count": 5}, "absent": [], "tolerances": {"rate": 1e-6}}]}
    checked = worker.verify(tmp_path, {}, suite)
    assert checked["cases"][0]["issues"] == [
        {"metric": "meets_limit", "reason": "missing_or_incorrect"},
        {"metric": "count", "reason": "missing_or_incorrect"},
    ]


def test_primary_input_mismatch_returns_headers_without_running_code(tmp_path):
    (tmp_path / "data.csv").write_text("site,burden\ns1,17\n", encoding="utf-8")
    request = tmp_path / "request.json"
    request.write_text(json.dumps({"measurement_id": "test", "inputs": {
        "data_file": "data.csv", "csv_schema": {"columns": [{"name": "site"}, {"name": "value"}]}}}), encoding="utf-8")
    output = tmp_path / "results.json"
    worker.main(request, output)
    result = json.loads(output.read_bytes())
    assert "observations" not in result
    assert result["execution_failure"] == {"status": "failed", "reason": "csv_header_mismatch",
                                           "expected_header": ["site", "value"], "observed_header": ["site", "burden"]}
