"""Freeze an approved baseline and describe the scope of its follow-up."""

import hashlib
import json
from pathlib import Path
import re
from typing import Literal

from pydantic import Field

from .approval import sha256_file
from .baseline_checks import is_number
from .csv_schema import CsvSchema
from .model_roles import save_role_record
from .role_contracts import Contract, DraftDesign


MANIFEST = "analysis-contract.json"
SOURCE = "baseline_analysis.py"


class BaselineMetric(Contract):
    key: str = Field(min_length=1, max_length=100)
    abs_tol: float = Field(default=0, ge=0)
    rel_tol: float = Field(default=0, ge=0, lt=1)


class BaselineValue(BaselineMetric):
    expected: int | float


class Scope(Contract):
    input_encoding: str = Field(min_length=1, max_length=4000)
    cohort: str = Field(min_length=1, max_length=8000)
    estimator: str = Field(min_length=1, max_length=8000)
    held_fixed: list[str] = Field(min_length=1, max_length=32)
    change: str = Field(min_length=1, max_length=8000)


class Spec(Scope):
    metrics: list[BaselineMetric] = Field(min_length=1, max_length=32)


class AnalysisContract(Contract):
    schema_version: Literal[1]
    scope: Scope
    original_design: DraftDesign
    csv_schema: CsvSchema | None = None
    baseline_job: str
    design_sha256: str
    data_sha256: str
    source_sha256: str
    result_sha256: str
    checks: list[BaselineValue] = Field(min_length=1, max_length=32)

    def handoff(self):
        return {"scope": self.scope.model_dump(mode="json"),
                "original_design": self.original_design.model_dump(mode="json"),
                "baseline_job": self.baseline_job, "baseline_module": SOURCE,
                "required_baseline_metrics": [check.key for check in self.checks]}


def load(path):
    record = AnalysisContract.model_validate_json(path.read_bytes())
    source = path.with_name(SOURCE)
    if not source.is_file() or source.stat().st_size > 70_000 or sha256_file(source) != record.source_sha256:
        raise ValueError("The saved baseline program differs from the analysis contract.")
    return record


def freeze(job_path, design_path, spec_path, folder):
    job = json.loads(job_path.read_bytes())
    approval = json.loads(job_path.with_suffix(".locust-approval.json").read_bytes())
    design = json.loads(design_path.read_bytes())
    spec = Spec.model_validate_json(spec_path.read_bytes())
    names = [job["script"], *job["inputs"]]
    if (any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", name) for name in [job["plan_id"], *names])
            or any(job_path.with_name(name).resolve().parent != job_path.parent.resolve() for name in names)
            or approval["plan_sha256"] != sha256_file(job_path)
            or approval["inputs"] != {name: sha256_file(job_path.with_name(name)) for name in names}
            or SOURCE in names):
        raise ValueError("The original job files must match their exact Locust approval.")
    request = json.loads(job_path.with_name("request.json").read_bytes())
    key = hashlib.sha256(json.dumps(approval, sort_keys=True).encode()).hexdigest()[:16]
    receipt_folder = job_path.parent / f"locust-{job['plan_id']}-{key}"
    receipt = json.loads((receipt_folder / "_receipt.json").read_bytes())
    result = receipt_folder / "results.json"
    value = json.loads(result.read_bytes())
    result_digest = sha256_file(result)
    if (receipt["outputs"].get("results.json") != result_digest or value.get("schema_version") != 1
            or value.get("measurement_id") != request["measurement_id"]
            or value.get("execution_failure") or value.get("scientific_verification", {}).get("status") == "failed"):
        raise ValueError("The original result must match a successful Locust receipt.")
    if design["status"] != "ready_for_review" or design["review"]["verdict"] != "ready":
        raise ValueError("The original design must have a ready review.")
    approved_design = request["inputs"].get("design_sha256")
    if approved_design is not None and approved_design != sha256_file(design_path):
        raise ValueError("The original design differs from the approved job.")
    keys = [metric.key for metric in spec.metrics]
    observations = value.get("observations", {})
    if len(set(keys)) != len(keys) or not all(is_number(observations.get(key)) for key in keys):
        raise ValueError("Baseline metrics must be unique finite observations from the original result.")
    source_name = "compute.py" if "compute.py" in names else job["script"]
    source = job_path.with_name(source_name).read_bytes()
    source_digest = hashlib.sha256(source).hexdigest()
    if len(source) > 70_000 or source_digest != approval["inputs"][source_name]:
        raise ValueError("Use the exact approved baseline Python program, limited to 70 KB.")
    record = AnalysisContract.model_validate({"schema_version": 1,
        "scope": spec.model_dump(exclude={"metrics"}), "original_design": design["design"],
        "csv_schema": request["inputs"].get("csv_schema"), "baseline_job": str(receipt["slurm_job_id"]),
        "design_sha256": sha256_file(design_path),
        "data_sha256": approval["inputs"][request["inputs"]["data_file"]], "source_sha256": source_digest,
        "result_sha256": result_digest, "checks": [{**metric.model_dump(), "expected": observations[metric.key]}
                                                     for metric in spec.metrics]})
    folder.mkdir(parents=True, exist_ok=False)
    (folder / SOURCE).write_bytes(source)
    save_role_record(folder / MANIFEST, record.model_dump(mode="json", exclude_none=True))
