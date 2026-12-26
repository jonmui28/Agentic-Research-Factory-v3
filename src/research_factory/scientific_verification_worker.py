"""Run approved Python against declared scientific fixtures before the primary data."""

import csv
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


def read(path):
    return json.loads(path.read_bytes())


def number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def csv_columns(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        return next(csv.reader(source, strict=True), [])


def csv_diagnostic(request, path, reason):
    schema = request["inputs"].get("csv_schema")
    if schema is None:
        return {"reason": reason} if reason else None
    expected = [column["name"] for column in schema["columns"]]
    try:
        observed = csv_columns(path)
    except (UnicodeError, csv.Error, OSError):
        observed = None
    if observed != expected:
        reason = "csv_header_mismatch"
    if reason:
        return {"reason": reason, "expected_header": expected, "observed_header": observed}
    return None


def run_program(directory, request, data_path, timeout):
    diagnostic = csv_diagnostic(request, data_path, None)
    if diagnostic:
        return None, diagnostic
    with tempfile.TemporaryDirectory(dir=directory) as temporary:
        stage = Path(temporary)
        shutil.copyfile(directory / "compute.py", stage / "compute.py")
        if request["inputs"].get("analysis_contract_sha256"):
            shutil.copyfile(directory / "baseline_analysis.py", stage / "baseline_analysis.py")
        shutil.copyfile(data_path, stage / request["inputs"]["data_file"])
        (stage / "request.json").write_text(json.dumps(request), encoding="utf-8")
        try:
            result = subprocess.run([sys.executable, "-B", "compute.py", "request.json", "result.json"],
                                    cwd=stage, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            return None, "timed_out"
        if result.returncode:
            return None, "program_failed"
        output = stage / "result.json"
        if not output.is_file() or output.is_symlink() or output.stat().st_size > 60_000:
            return None, "invalid_output_file"
        try:
            value = read(output)
            json.dumps(value, allow_nan=False)
        except (UnicodeError, ValueError):
            return None, "invalid_output_json"
        if (not isinstance(value, dict) or type(value.get("schema_version")) is not int or value["schema_version"] != 1
                or value.get("measurement_id") != request["measurement_id"]):
            return None, "invalid_output_identity"
        observations = value.get("observations")
        if not isinstance(observations, dict) or not observations or not all(map(number, observations.values())):
            return None, "invalid_observations"
        return value, None


def matches(actual, expected, tolerance):
    if not number(actual):
        return False
    try:
        return actual == expected or abs(actual - expected) <= tolerance
    except OverflowError:
        return False


def tolerance_for(check, key):
    return check["tolerances"].get(key, 0) if "tolerances" in check else check.get("abs_tol", 0)


def verify(directory, request, suite):
    outcomes = []
    for check in suite["cases"]:
        path = directory / check["data"]
        value, error = run_program(directory, request, path, suite["timeout_seconds"])
        issues = []
        if error:
            issues.append(error if isinstance(error, dict) else csv_diagnostic(request, path, error))
        else:
            observations = value["observations"]
            issues.extend({"metric": key, "reason": "missing_or_incorrect"}
                          for key, expected in check["expected"].items()
                          if not matches(observations.get(key), expected, tolerance_for(check, key)))
            issues.extend({"metric": key, "reason": "must_be_omitted"}
                          for key in check["absent"] if key in observations)
        outcomes.append({"id": check["id"], "issues": issues})
    status = "failed" if any(row["issues"] for row in outcomes) else "passed"
    return {"status": status, "cases": outcomes}


def main(request_path, output):
    directory = request_path.resolve().parent
    request = read(request_path)
    data_name = request["inputs"]["data_file"]
    if not isinstance(data_name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", data_name):
        raise ValueError("Use a simple primary dataset filename.")
    suite = directory / "verification-suite.json"
    verification = verify(directory, request, read(suite)) if suite.is_file() else None
    result = {"schema_version": 1, "measurement_id": request["measurement_id"]}
    if verification is None or verification["status"] == "passed":
        path = directory / data_name
        value, error = run_program(directory, request, path, None)
        if error:
            details = error if isinstance(error, dict) else csv_diagnostic(request, path, error)
            if verification is None:
                result["execution_failure"] = {"status": "failed", **details}
            else:
                verification.update(status="failed", primary_error=details if details.keys() != {"reason"} else error)
        else:
            result.update(value)
    if verification is not None:
        result["scientific_verification"] = verification
    output.write_text(json.dumps(result, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
