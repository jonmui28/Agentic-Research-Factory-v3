"""Offline paired comparison. Recheck all original grades against each candidate's own source lock."""
import csv
import json
from collections import Counter
from itertools import product
from pathlib import Path

import run
import score

HERE = Path(__file__).resolve().parent
BASE = HERE / "results"
CANDIDATE = HERE / "replay"
ALLOWED_CHANGES = ["src/research_factory/question_routing.py","src/research_factory/research_project.py"]


def read(path):
    return json.loads(path.read_bytes())


def audit(folder, title, answers, questions):
    rows = [json.loads(line) for line in (folder / (title + ".jsonl")).read_bytes().splitlines()]
    with (folder / (title + ".csv")).open(encoding="utf8", newline="") as stream:
        grades = list(csv.DictReader(stream))
    outcomes = {}
    for row, saved in zip(rows, grades, strict=True):
        mark = score.grade(row, answers)
        assert all(('' if value is None else str(value)) == saved[k] for k, value in mark.items())
        key = (row["case"], row.get("wording",0), row["rounds"], row.get("repeat",1))
        assert key not in outcomes
        assert row["question"] == questions[key[0]][key[1]]
        assert row["reversed_inputs"] == (key[-1] == 2)
        assert not row["external"] and len(row["tools"]) <= 1
        assert row["status"] not in {"error", "budget_stop"}
        if row["tools"]:
            values = row["artifacts"]
            assert row["receipts"] and row["routes"] == row["tools"] and mark["numeric"]
            assert row["receipt_digests"] == {k:run.wf.digest(obj) for k, obj in values.items()}
            assert row["evidence"] == run.wf.digest(values)
        outcomes[key] = row, mark
    return outcomes


def compare():
    if not __debug__:
        raise ValueError("Assertions must be enabled")
    original = read(HERE/"freeze.json")
    updated = read(CANDIDATE/"freeze.json")
    assert original["files"].keys() == updated["files"].keys()
    changed = sorted(k for k in updated["files"] if updated["files"][k] != original["files"][k])
    assert changed == sorted(ALLOWED_CHANGES)
    for path, expected in updated["files"].items():
        if run.hashed(HERE.parents[1]/path) != expected:
            raise ValueError(f"Changed source or registration input: {path}")
    questions = read(HERE/"questions.json")
    answers = score.keys(read(HERE/"records.json"))
    original_rows = audit(BASE, "trials", answers, questions)
    updated_rows = audit(CANDIDATE, "trials", answers, questions)
    assert set(original_rows) == set(updated_rows) == set(product(questions, (0,1), (0,2), (1,2)))
    pairs = []
    for case, wording, rounds in product(questions, (0,1), (0,2)):
        item = dict(case=case, wording=wording, rounds=rounds)
        for label, dataset in [("original",original_rows), ("candidate",updated_rows)]:
            repeats = [dataset[case,wording,rounds,r] for r in (1,2)]
            assert len({(r["packet"],r["status"],tuple(r["routes"]),tuple(r["tools"]),
                         m["value"],m["pass_case"],r.get("request")) for r, m in repeats}) == 1
            r, m = repeats[0]
            item[label] = m["pass_case"]
            item[label+"_outcome"] = r["status"]
            item[label+"_clarification"] = r.get("request","")
        assert len({d[case,wording,b,r][0]["packet"] for d in (original_rows,updated_rows)
                    for b,r in product((0,2),(1,2))})==1
        pairs.append(item)
    for folder in (BASE,CANDIDATE):
        controls = audit(folder, "controls", answers, questions)
        assert len(controls)==6
        print(folder.name, "controls", sum(m["pass_case"] for _, m in controls.values()), "of 6")
    for rounds in (0,2):
        rows = [p for p in pairs if p["rounds"]==rounds]
        print(rounds,"paired changes",Counter((p["original"],p["candidate"]) for p in rows))
    return pairs


if __name__ == "__main__":
    print(json.dumps(compare(),ensure_ascii=True,indent=2))
