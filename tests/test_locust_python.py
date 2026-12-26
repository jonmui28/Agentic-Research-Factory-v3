import hashlib
import io
import json
from zipfile import ZipFile

import pytest

from research_factory.cli import build_parser
from research_factory import locust_python


def test_locust_python_pins_the_job_and_collects_only_declared_outputs(tmp_path, monkeypatch):
    script = tmp_path / "job.py"
    script.write_text("print('job')\n", encoding="utf-8")
    job = tmp_path / "job.json"
    job.write_text(json.dumps({
        "schema_version": 1, "plan_id": "local-approval-test", "script": "job.py",
        "inputs": [], "args": [], "outputs": ["answer.json"],
    }), encoding="utf-8")
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps({
        "host": "locust.example.test", "user": "researcher", "account": "team", "partition": "compute",
        "qos": "normal", "minutes": 5, "memory_mb": 1024, "python": "worker/bin/python",
    }), encoding="utf-8")
    calls = []
    answer = b'{"value":42}\n'

    def submit(target, command, bundle):
        assert "sbatch" in command and "submitting" in command
        with ZipFile(io.BytesIO(bundle)) as archive:
            assert set(archive.namelist()) == {"job.py", "_job.json", "_worker.py"}
        calls.append("submitted")
        return b"45678\n"

    def retrieve(target, remote, job_id):
        output = io.BytesIO()
        with ZipFile(output, "w") as archive:
            archive.writestr("answer.json", answer)
            archive.writestr("_stdout.log", b"")
            archive.writestr("_stderr.log", b"")
            archive.writestr("_receipt.json", json.dumps({
                "slurm_job_id": job_id, "outputs": {"answer.json": hashlib.sha256(answer).hexdigest()},
            }))
        return output.getvalue()

    monkeypatch.setattr(locust_python, "_ssh", submit)
    monkeypatch.setattr(locust_python, "_retrieve", retrieve)
    parser = build_parser()
    options = ["--job", str(job), "--ssh-profile", str(profile)]
    run = parser.parse_args(["locust-python", "run", *options])
    with pytest.raises(ValueError, match="Approve the exact"):
        run.handler(run)
    approve = parser.parse_args(["locust-python", "approve", *options, "--phrase", "APPROVE local-approval-test"])
    assert approve.handler(approve) == 0
    assert run.handler(run) == 0
    assert run.handler(run) == 0
    assert calls == ["submitted"]
    result_dir, = tmp_path.glob("locust-local-approval-test-*")
    assert (result_dir / "answer.json").read_bytes() == answer
    script.write_text("print('changed')\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Approve the exact"):
        run.handler(run)
    assert calls == ["submitted"]


def test_locust_collection_rejects_undeclared_files(tmp_path):
    result = io.BytesIO()
    with ZipFile(result, "w") as archive:
        archive.writestr("../unapproved.txt", b"unexpected")
    with pytest.raises(ValueError, match="unexpected set"):
        locust_python._collect(result.getvalue(), {"outputs": ["answer.json"]}, "42", tmp_path / "results")
