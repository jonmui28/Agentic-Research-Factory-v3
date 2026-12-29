"""Publish verified, numeric-only custom study summaries to the installation MLflow server."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile

from . import tracking
from .measurement_tracking import _publish


def _read(path: Path):
    return json.loads(path.read_bytes())


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def publish_study(folder: Path, study: str, series: str, metrics: dict) -> dict:
    """Call after selection and scoring. Persist only verified receipts; retries reuse the run."""
    if not all(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", value)
               for value in (study, series)):
        raise ValueError("Expected short, non-sensitive study and series IDs.")
    if not isinstance(metrics, dict) or not metrics or not all(
        isinstance(key, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,180}", key)
        and type(value) in (float, int) and math.isfinite(value)
        for key, value in metrics.items()
    ):
        raise ValueError("Supply a nonempty set of finite, named numerical study metrics.")
    uri = tracking.installation_uri()
    if not uri:
        raise RuntimeError("Configure hosted MLflow before publishing a study.")
    experiment_name = "v3-" + study
    experiment = tracking.prepare_tracking(
        folder, experiment_name, shared=tracking.SharedTracking(uri, experiment_name)
    )
    if experiment.remote_uri != uri:
        raise RuntimeError("Unexpected tracking destination.")
    expected = {k: float(v) for k, v in metrics.items()}
    payload = json.dumps(expected, sort_keys=True, separators=(",", ":"), allow_nan=False)
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    run_id = _publish(experiment, series, 1, digest, expected)
    remote = experiment.client.get_run(run_id)
    if (remote.info.status != "FINISHED"
            or str(remote.info.experiment_id) != str(experiment.experiment_id)
            or remote.data.tags.get("result_sha256") != digest
            or remote.data.tags.get("series") != series
            or remote.data.metrics != expected):
        raise RuntimeError(f"Hosted MLflow verification failed for {study}/{series}, run {run_id}.")
    receipt = dict(server=uri, study=study, experiment=str(experiment.experiment_id),
                   series=series, run=run_id, metrics=len(expected), sha256=digest, verified=True)
    path = folder / "mlflow-receipts" / study / f"{series}-{digest}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or _read(path) != receipt:
        with NamedTemporaryFile(dir=path.parent, mode="w", delete=False, encoding="utf8") as file:
            json.dump(receipt, file, sort_keys=True, indent=2)
        Path(file.name).replace(path)
    return receipt


def paired_scores(folder: Path):
    """Extract only the final scores of a fully sealed paired study."""
    locks = _read(folder / "all-locked.json")
    plan = _read(folder / "plan.json")
    expected = {(k, a) for k in plan["problems"] for a in plan["arms"]}
    if not expected or not all(isinstance(s, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,44}", s)
                               for pair in expected for s in pair):
        raise ValueError("Expected a nonempty set of study and arm identifiers.")
    runs = {}
    with (folder / "scores.csv").open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            key, arm = row["dataset"], row["arm"]
            if (key, arm) not in expected or (key, arm) in runs:
                raise ValueError("Unexpected or repeated study score.")
            branch = folder / key / arm
            selection = branch / "selection.json"
            index = plan["arms"].index(arm)
            if locks[key][index] != _sha(selection):
                raise ValueError("Final decision lock differs from the selected study.")
            choice = _read(selection)
            trial = choice["trial"]
            if type(trial) is not int or trial < 1 or trial > plan["rounds"]:
                raise ValueError("Selected trial outside the declared budget.")
            design = folder / key / "shared" if trial == 1 else branch / str(trial)
            job = design / "test"
            checked = _read(job / "checked.json")
            output, = job.glob("locust-*/measurement.json")
            metric = {"ROC AUC": "auc", "MAE": "mae"}[row["metric"]]
            summary = _read(branch / "test.json")
            if not (summary == _read(job / "metrics.json")
                    and checked["output"] == _sha(output)
                    and checked["receipt"] == _sha(output.parent / "_receipt.json")
                    and checked["manifest"] == _sha(job / "job.json")
                    and choice["source"] == _sha(design / "candidate.py")
                    and choice["source"] in checked["source"].values()
                    and int(row["selected"]) == trial and int(row["n_test"]) == summary["n"]
                    and float(row["score"]) == summary[metric]
                    and float(row["loss"]) == summary["loss"]):
                raise ValueError(f"Final score does not match locked records for {key}/{arm}.")
            values = {k: summary[k] for k in ("mae", "rmse", "bias", "auc", "loss") if k in summary}
            values.update(test_rows=summary["n"], selected_trial=trial)
            for record in choice["history"]:
                values[f"development.loss.{record['trial']}"] = record["measurement"]["loss"]
            runs[key, arm] = values
    if set(runs) != expected:
        raise ValueError("Incomplete scores. Finish the paired study before uploading.")
    return {key + "-" + arm: values for (key, arm), values in runs.items()}


def publish_folder(folder: Path) -> list[dict]:
    """Only a declared aggregate file or a fully checked factory scorecard is eligible."""
    manifest = folder / "hosted-metrics.json"
    if manifest.is_file():
        if (folder / "plan.json").is_file() and (folder / "scores.csv").is_file():
            raise ValueError("A manual summary cannot override a paired scorecard.")
        records = _read(manifest)
        if not isinstance(records, dict) or not records:
            raise ValueError("hosted-metrics.json must map series names to numerical summaries.")
    else:
        records = paired_scores(folder)
    return [publish_study(folder, folder.name, name, values) for name, values in records.items()]


def sync_studies(root: Path) -> list[dict]:
    receipts = []
    failed = []
    if not root.is_dir():
        raise ValueError("Choose an existing v3 runs directory.")
    for directory in sorted(root.iterdir()):
        if not directory.is_dir() or directory.is_symlink():
            continue
        if not ((directory / "hosted-metrics.json").is_file()
                or all((directory / f).is_file() for f in ("scores.csv", "plan.json", "all-locked.json"))):
            continue
        try:
            receipts.extend(publish_folder(directory))
        except Exception as exc:
            failed.append(f"{directory.name}: {type(exc).__name__}")
    if failed:
        raise RuntimeError("MLflow sync incomplete. Retry after fixing " + ", ".join(failed))
    return receipts


def _command(args):
    if args.tracking_command == "sync":
        receipts = sync_studies(args.runs_dir.resolve())
    else:
        folder = args.study.resolve()
        if not tracking.installation_uri():
            raise RuntimeError("Configure hosted MLflow before starting a custom study.")
        if args.runner:
            command = args.runner
            if command[0] == "--":
                command = command[1:]
            if not command:
                raise ValueError("Supply a Python runner after --.")
            status = subprocess.call([sys.executable, *command])
            if status:
                return status
        receipts = publish_folder(folder)
    print(json.dumps(receipts, indent=2))
    return 0


def add_commands(commands):
    sync = commands.add_parser("sync", help="Verify and publish completed custom studies.")
    sync.add_argument("--runs-dir", type=Path, default=Path("runs"))
    study = commands.add_parser("study", help="Publish a study, optionally running its Python driver first.")
    study.add_argument("study", type=Path)
    study.add_argument("runner", nargs=argparse.REMAINDER, help="-- runner.py [args ...]")
    for parser in (sync, study):
        parser.set_defaults(handler=_command)
