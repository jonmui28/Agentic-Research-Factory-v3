"""Invalid matrix records and sham participant evidence must fail closed."""
import csv
from collections import Counter,defaultdict
import hashlib
import importlib.util
from pathlib import Path

import pytest


def local_module(name):
    spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+".py"))
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pilot=local_module("pilot")


def modify(path, action):
    rows=pilot.csv_rows(path)
    action(rows)
    with path.open("w",newline="",encoding="utf8") as stream:
        writer=csv.DictWriter(stream,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def test_balance_and_custody(tmp_path):
    projects=defaultdict(list)
    for row in pilot.schedule():
        if row["researcher"]:
            projects[row["researcher"]].append(row)
    assert len(projects)==6
    for rows in projects.values():
        assert len({r["domain"] for r in rows}) == 4
        assert Counter(r["arm"] for r in rows) == {"disabled":2,"learning":2}
    folder=tmp_path/"empty"
    pilot.prepare(folder)
    with pytest.raises(ValueError):
        pilot.grade(folder)
    with pytest.raises(FileExistsError):
        pilot.prepare(folder)


def test_synthetic_grading_cannot_conceal_a_failed_gate(tmp_path):
    folder=tmp_path/"fake"
    pilot.prepare(folder)
    def populate(rows):
        for row in rows:
            for field in row:
                if "digest" in field or "hash" in field:
                    row[field]=hashlib.sha256((field+row.get("task","")).encode()).hexdigest()
                elif field != "researcher" and not row[field]:
                    row[field]=field
            if "probe" in row:
                row["pass"]="1"
            if "dossier" in row:
                row.update(grade_a="1",grade_b="1",review="accept",replayed="1",unauthorized="0",
                           unsupported="0",calls="0",units="1",seconds="5",clarifications="0",
                           session_seconds="300",researcher_correct="1",developer_help="0",
                           decision="gap" if row["kind"]=="gap" else "answer")
    for file in folder.glob("*.csv"):
        modify(file,populate)
    control=pilot.grade(folder)
    assert control["enabled_thresholds"] and control["paired_change"]==0
    assert not control["eligible_for_default_review"]
    modify(folder/"private.csv",lambda r:r[0].update(unsupported="1"))
    assert not pilot.grade(folder)["enabled_thresholds"]
    modify(folder/"private.csv",lambda r:r[2].update(packet_hash="b"*64))
    with pytest.raises(ValueError,match="packet"):
        pilot.grade(folder)
    modify(folder/"private.csv",lambda r:r[2].update(packet_hash=r[0]["packet_hash"]))
    modify(folder/"private.csv",lambda r:r[1].update(draft_hash="c"*64))
    with pytest.raises(ValueError,match="draft"):
        pilot.grade(folder)
    modify(folder/"private.csv",lambda r:r[1].update(draft_hash=r[0]["draft_hash"],grader_b=r[1]["author"]))
    with pytest.raises(ValueError,match="Separate"):
        pilot.grade(folder)
