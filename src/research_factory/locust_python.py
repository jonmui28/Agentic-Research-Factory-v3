"""Approve, submit, and retrieve a bounded Python job through Locust Slurm."""

import hashlib
import io
import json
from pathlib import Path
import re
import shlex
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from .approval import sha256_file
from .model_roles import save_role_record
from .ssh_campaign import _retrieve, _ssh, read_target


_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
_WORKER = Path(__file__).with_name("locust_python_worker.py")
_RECEIPTS = {"_receipt.json", "_stdout.log", "_stderr.log"}


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _read_job(path, profile):
    raw = path.read_bytes()
    plan = json.loads(raw)
    if (not isinstance(plan, dict)
            or set(plan) != {"schema_version", "plan_id", "script", "inputs", "args", "outputs"}
            or type(plan["schema_version"]) is not int or plan["schema_version"] != 1):
        raise ValueError("Expected a version 1 Locust Python job manifest.")
    if not all(isinstance(plan[key], list) for key in ("inputs", "args", "outputs")):
        raise ValueError("The job inputs, args, and outputs must be lists.")
    names = [plan["plan_id"], plan["script"], *plan["inputs"], *plan["outputs"]]
    if any(not isinstance(name, str) or not _NAME.fullmatch(name) for name in names):
        raise ValueError("Use simple file names and a simple plan ID.")
    if (not plan["script"].endswith(".py") or not plan["outputs"]
            or len(set(name.casefold() for name in names[1:])) != len(names) - 1):
        raise ValueError("Specify a Python script and distinct input and output names.")
    if any(not isinstance(arg, str) or "\0" in arg for arg in plan["args"]):
        raise ValueError("Arguments must be plain strings.")
    payload = {}
    total = 0
    for name in (plan["script"], *plan["inputs"]):
        candidate = path.parent / name
        if not candidate.is_file() or not candidate.resolve().is_relative_to(path.parent):
            raise ValueError(f"Job input is outside its directory or missing: {name}")
        total += candidate.stat().st_size
        if total > 100_000_000:
            raise ValueError("The Python job input bundle exceeds 100 MB.")
        payload[name] = candidate.read_bytes()
    worker = _WORKER.read_bytes()
    target = read_target(profile)
    fingerprint = {
        "plan_sha256": _hash(raw), "inputs": {name: _hash(data) for name, data in payload.items()},
        "worker_sha256": _hash(worker), "runner_sha256": sha256_file(Path(__file__)), "target": target,
    }
    return plan, payload | {"_job.json": raw, "_worker.py": worker}, target, fingerprint


def _approval_path(job):
    return job.with_name(job.stem + ".locust-approval.json")


def _submit(target, remote, bundle):
    interpreter = '"$HOME"/' + target["python"]
    worker = (f'umask 077; {interpreter} -m zipfile -e input.zip stage && cd stage && '
              f'OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 {interpreter} -B _worker.py')
    slurm = ["sbatch", "--parsable", f"--account={target['account']}", f"--partition={target['partition']}",
             f"--qos={target['qos']}", f"--time={target['minutes']}", "--nodes=1", "--ntasks=1",
             "--cpus-per-task=1", f"--mem={target['memory_mb']}M", "--no-requeue", "--output=slurm.log",
             "--wrap", worker]
    command = (
        f'umask 077; mkdir -p {remote} && cd {remote} || exit; '
        'if test -s job-id; then cat job-id; exit; fi; '
        'if ! mkdir submitting 2>/dev/null; then echo "Submission state uncertain; inspect the job." >&2; exit 1; fi; '
        f'if ! cat >input.zip || ! {interpreter} -m zipfile -t input.zip >/dev/null; then '
        'rm -f input.zip; rmdir submitting; exit 1; fi; '
        f'{shlex.join(slurm)} >job-id.tmp && mv job-id.tmp job-id && cat job-id'
    )
    job_id = _ssh(target, command, bundle).decode().strip().split(";", 1)[0]
    if not job_id.isascii() or not job_id.isdigit():
        raise RuntimeError("Slurm did not return a numeric job ID.")
    return job_id


def _collect(data, plan, job_id, destination):
    with ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        expected = set(plan["outputs"]) | _RECEIPTS
        if len(entries) != len(expected) or {item.filename for item in entries} != expected:
            raise ValueError("Locust returned an unexpected set of output files.")
        if any(item.file_size > 20_000_000 for item in entries):
            raise ValueError("Locust returned an oversized output.")
        receipt = json.loads(archive.read("_receipt.json"))
        if receipt["slurm_job_id"] != job_id or set(receipt["outputs"]) != set(plan["outputs"]):
            raise ValueError("Locust returned a receipt for the wrong job or output set.")
        with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
            staged = Path(temporary) / "results"
            staged.mkdir()
            for name in expected:
                raw = archive.read(name)
                if name in receipt["outputs"] and _hash(raw) != receipt["outputs"][name]:
                    raise ValueError(f"Output hash mismatch for {name}.")
                (staged / name).write_bytes(raw)
            staged.rename(destination)
    return receipt


def command(args):
    job = args.job.expanduser().resolve()
    plan, payload, target, fingerprint = _read_job(job, args.ssh_profile)
    approval = _approval_path(job)
    if args.locust_action == "approve":
        if args.phrase != f"APPROVE {plan['plan_id']}":
            raise ValueError(f"Supply --phrase 'APPROVE {plan['plan_id']}' after reviewing the job.")
        save_role_record(approval, fingerprint)
        print(json.dumps({"approval": str(approval)}, indent=2))
        return 0
    if not approval.is_file() or json.loads(approval.read_text(encoding="utf-8")) != fingerprint:
        raise ValueError("Approve the exact Locust job, inputs, and profile before running it.")
    key = _hash(json.dumps(fingerprint, sort_keys=True).encode())
    destination = job.parent / f"locust-{plan['plan_id']}-{key[:16]}"
    if destination.is_dir():
        receipt = json.loads((destination / "_receipt.json").read_text(encoding="utf-8"))
        if any(sha256_file(destination / name) != receipt["outputs"][name] for name in plan["outputs"]):
            raise ValueError("The collected output changed.")
    else:
        with io.BytesIO() as buffer:
            with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
                for name, data in sorted(payload.items()):
                    archive.writestr(name, data)
            bundle = buffer.getvalue()
        remote = '"$HOME"/research-factory-python/' + key
        job_id = _submit(target, remote, bundle)
        print(f"Locust job {job_id} submitted or recovered.", flush=True)
        receipt = _collect(_retrieve(target, remote, job_id), plan, job_id, destination)
    print(json.dumps({"directory": str(destination), **receipt}, indent=2))
    return 0


def add_parser(commands):
    parser = commands.add_parser("locust-python", help="Run approved Python jobs on a Locust Slurm worker.")
    actions = parser.add_subparsers(dest="locust_action", required=True)
    for name in ("approve", "run"):
        action = actions.add_parser(name)
        action.add_argument("--job", required=True, type=Path, help="Versioned job manifest.")
        action.add_argument("--ssh-profile", required=True, type=Path, help="Existing Locust worker profile.")
        if name == "approve":
            action.add_argument("--phrase", required=True)
        action.set_defaults(handler=command)
