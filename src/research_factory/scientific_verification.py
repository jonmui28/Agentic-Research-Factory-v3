"""Stage explicit reviewer-approved scientific fixtures for an analysis job."""

import json
from pathlib import Path
import shutil
from typing import Annotated, Literal

from pydantic import Field, TypeAdapter, model_validator

from .approval import sha256_file
from .model_roles import save_role_record
from .role_contracts import Contract


WORKER = Path(__file__).with_name("scientific_verification_worker.py")
SUITE = "verification-suite.json"
SCRIPT = "verify.py"


class Fixture(Contract):
    id: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,59}$")
    data: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")
    expected: dict[str, int | float] = Field(min_length=1, max_length=32)
    absent: list[str] = Field(default_factory=list, max_length=32)


class FixtureCheck(Fixture):
    abs_tol: float = Field(default=0, ge=0)


MetricTolerances = dict[str, Annotated[float, Field(ge=0, allow_inf_nan=False)]]
METRIC_TOLERANCES = TypeAdapter(MetricTolerances)


class MetricFixtureCheck(Fixture):
    tolerances: MetricTolerances = Field(default_factory=dict, max_length=32)

    @model_validator(mode="after")
    def check_tolerance_keys(self):
        if self.tolerances.keys() - self.expected.keys():
            raise ValueError("A metric tolerance needs a corresponding expected value.")
        return self


class VerificationSuite(Contract):
    schema_version: Literal[1]
    timeout_seconds: int = Field(default=30, ge=1, le=120)
    cases: list[FixtureCheck] = Field(min_length=1, max_length=12)


class MetricVerificationSuite(Contract):
    schema_version: Literal[2]
    timeout_seconds: int = Field(default=30, ge=1, le=120)
    cases: list[MetricFixtureCheck] = Field(min_length=1, max_length=12)


SUITE_FORMAT = TypeAdapter(Annotated[VerificationSuite | MetricVerificationSuite, Field(discriminator="schema_version")])


def specification(path, data_name):
    suite = SUITE_FORMAT.validate_json(path.read_bytes())
    files = [case.data for case in suite.cases]
    reserved = {data_name.casefold(), SCRIPT, SUITE, "compute.py", "request.json", "results.json",
                "job.json", "profile.json", "job.locust-approval.json", "baseline_analysis.py"}
    if len({case.id for case in suite.cases}) != len(suite.cases):
        raise ValueError("Scientific check IDs must be unique.")
    if len({name.casefold() for name in files}) != len(files) or any(name.casefold() in reserved for name in files):
        raise ValueError("Use distinct fixture filenames outside the job's reserved names.")
    if any(case.expected.keys() & set(case.absent) for case in suite.cases):
        raise ValueError("A check cannot require and forbid the same metric.")
    fixtures = {}
    for name in files:
        source = (path.parent / name).resolve()
        if source.parent != path.parent.resolve() or not source.is_file() or source.stat().st_size > 1_000_000:
            raise ValueError("Each fixture must be a file no larger than 1 MB beside the suite.")
        fixtures[name] = sha256_file(source)
    result = {"suite": suite.model_dump(mode="json"), "fixtures": fixtures,
              "worker_sha256": sha256_file(WORKER)}
    audit = path.with_name("check-design.json")
    if audit.is_file():
        record = json.loads(audit.read_bytes())
        if record.get("suite_sha256") != sha256_file(path) or record.get("fixture_sha256") != fixtures:
            raise ValueError("The drafted suite or its fixtures differ from the independently checked files.")
        result["design_sha256"] = record["design_sha256"]
    return result


def stage(path, spec, job):
    shutil.copyfile(WORKER, job / SCRIPT)
    save_role_record(job / SUITE, spec["suite"])
    for name, digest in spec["fixtures"].items():
        shutil.copyfile(path.parent / name, job / name)
        if sha256_file(job / name) != digest:
            raise ValueError(f"Scientific fixture {name} changed while staging.")


def inputs(spec):
    return ["compute.py", SUITE, *spec["fixtures"]] if spec is not None else []


def staged_matches(job, spec):
    return (sha256_file(job / SCRIPT) == spec["worker_sha256"]
            and json.loads((job / SUITE).read_bytes()) == spec["suite"]
            and all(sha256_file(job / name) == digest for name, digest in spec["fixtures"].items()))
