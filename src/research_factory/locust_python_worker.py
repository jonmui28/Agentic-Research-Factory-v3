"""Standard-library worker staged beside an approved Python job."""

import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile


def main():
    plan = json.loads(Path("_job.json").read_text(encoding="utf-8"))
    with Path("_stdout.log").open("wb") as out, Path("_stderr.log").open("wb") as error:
        status = subprocess.run(
            [sys.executable, "-B", plan["script"], *plan["args"]], stdout=out, stderr=error, check=False,
        ).returncode
    if status:
        sys.stderr.buffer.write(Path("_stderr.log").read_bytes()[-4000:])
        raise SystemExit(status)
    files = [Path(name) for name in plan["outputs"]]
    for path in [*files, Path("_stdout.log"), Path("_stderr.log")]:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 20_000_000:
            raise ValueError(f"Missing, linked, or oversized output: {path.name}")
    receipt = {
        "slurm_job_id": os.environ["SLURM_JOB_ID"],
        "hostname": socket.gethostname(),
        "python": sys.version.split()[0],
        "outputs": {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in files},
    }
    Path("_receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    temporary = Path("../result.zip.tmp")
    with ZipFile(temporary, "w", ZIP_DEFLATED) as archive:
        for path in [*files, Path("_stdout.log"), Path("_stderr.log"), Path("_receipt.json")]:
            archive.write(path, path.name)
    temporary.replace("../result.zip")


if __name__ == "__main__":
    main()
