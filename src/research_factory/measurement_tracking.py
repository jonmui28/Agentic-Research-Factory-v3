"""Hosted numerical results for reviewed Locust measurements and factory benchmarks."""

from __future__ import annotations

import hashlib
import json
import math
import re
import tempfile
import time
import tomllib
from pathlib import Path

from . import tracking


def _publish(experiment, series, step, digest, observations, receipt=None):
    from mlflow.entities import Metric

    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", series) or type(step) is not int or step < 1:
        raise ValueError("Use a series identifier and a positive round.")
    if not isinstance(observations, dict) or not observations or not all(
        re.fullmatch(r"[a-zA-Z0-9_.-]{1,180}", key)
        and type(value) in (int, float) and math.isfinite(value)
        for key, value in observations.items()
    ):
        raise ValueError("Expected named finite numeric observations.")

    client = experiment.client
    query = f"tags.series = '{series}' AND tags.result_sha256 = '{digest}'"
    matches = client.search_runs([experiment.experiment_id], filter_string=query)
    for run in matches:
        if run.info.status == "FINISHED":
            return run.info.run_id
        if run.info.status == "RUNNING":
            raise RuntimeError("An export is already in progress for this result.")

    tags = {"series": series, "result_sha256": digest}
    with experiment.run(f"{series}-round-{step}", tags) as run:
        now = int(time.time() * 1000)
        metrics = [Metric(key, float(value), now, 0) for key, value in observations.items()]
        for start in range(0, len(metrics), 1000):
            client.log_batch(run.run_id, metrics=metrics[start:start + 1000], synchronous=True)
        if receipt:
            # Build a new file instead of copying logs, other outputs or worker details.
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / f"receipt{step}.json"
                path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
                client.log_artifact(run.run_id, str(path))
        return run.run_id


def publish_reviewed_result(root: Path, series: str, result: Path, receipt: Path,
                            review: dict, step: int = 1) -> str | None:
    """Publish only accepted, receipt-verified observations for a configured study."""
    if review.get("verdict") != "accept":
        raise ValueError("The results review must accept the analysis before publication.")
    uri = tracking.installation_uri()
    settings = tracking.project_tracking(root)
    if not uri or not settings or settings.uri != uri:
        return None

    raw = result.read_bytes()
    checksum = hashlib.sha256(raw).hexdigest()
    job_record = json.loads(receipt.read_bytes())
    if job_record["outputs"]["results.json"] != checksum:
        raise ValueError("Locust result differs from its job receipt.")
    job = str(job_record["slurm_job_id"])
    version = str(job_record["python"])
    if not re.fullmatch(r"[0-9]+", job) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,2}", version):
        raise ValueError("Unexpected job ID or Python version.")
    safe_receipt = {"slurm_job_id": job, "python": version, "outputs": {"results.json": checksum}}
    config_path = root / "research-factory.toml"
    config = tomllib.loads(config_path.read_text(encoding="utf-8")) if config_path.is_file() else {}
    study_id = config.get("project", {}).get("experiment_id", settings.experiment_name)
    experiment = tracking.prepare_tracking(root, study_id)
    if experiment.remote_uri != uri:
        raise RuntimeError("The configured MLflow destination changed.")
    return _publish(experiment, series, step, checksum, json.loads(raw)["observations"], safe_receipt)


def publish_benchmark(report: dict) -> str | None:
    """Record the built-in CLI benchmark's aggregate scores, excluding per-seed traces."""
    uri = tracking.installation_uri()
    if not uri:
        return None
    series = report["benchmark_id"]
    metrics = {f"{policy}.{key}": values[key] for policy, values in report["policies"].items()
               for key in ("mean_final_regret", "median_final_regret", "target_hit_rate")}
    payload = json.dumps(report, sort_keys=True, allow_nan=False).encode()
    digest = hashlib.sha256(payload).hexdigest()
    experiment = tracking.prepare_tracking(Path.cwd(), series, shared=tracking.SharedTracking(uri, series))
    return _publish(experiment, series, 1, digest, metrics)
