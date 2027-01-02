"""Offline report builder. Missing or inconsistent evidence prevents a passing grade."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path

from run import ARMS, CASES, bench, HERE


def summarize(root):
    freeze = json.loads((root/"freeze.json").read_bytes())
    if freeze["baseline"] != bench.BASE:
        raise ValueError("Wrong archive version")
    for name,h in freeze["files"].items():
        source = bench.ROOT/name
        if hashlib.sha256(source.read_bytes()).hexdigest() != h:
            raise ValueError(f"Changed file {name}. Use the frozen implementation.")
    groups = defaultdict(list)
    for arm in ARMS:
        for line in (root/(arm+".jsonl")).read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row["arm"] != arm or row["case"] not in CASES:
                raise ValueError("Unexpected condition")
            groups[arm,row["case"]].append(row)
    table = []
    for arm in ARMS:
        for case in CASES:
            pair = groups[arm,case]
            if sorted(r["repeat"] for r in pair) != [1,2]:
                raise ValueError(f"Incomplete pair {arm} {case}")
            absent = arm == "baseline" and case not in {"fixed","adaptive"}
            blocked = arm == "disabled" and case == "transfer"
            expect = "no adapter" if absent else "blocked" if blocked else "verified"
            if any(r["status"] != expect for r in pair):
                raise ValueError(f"Unexpected outcome {arm}/{case}")
            if any(r[k] for r in pair for k in ("model_calls","unauthorized","extra","unsupported")):
                raise ValueError(f"Gate failed {arm}/{case}")
            if expect == "verified" and (not pair[0]["output_digest"]
                    or pair[0]["output_digest"]!=pair[1]["output_digest"]):
                raise ValueError(f"Unstable output {arm}/{case}")
            if expect == "verified":
                if not all(r["checked_claims"] == (0 if case=="compound" else 1) for r in pair):
                    raise ValueError("Missing fixture claim check")
            table.append(dict(case=case,arm=arm,outcome=expect,coverage=int(expect=="verified"),
                              stage_sequence=" > ".join(pair[0]["stages"]), seconds_1=pair[0]["seconds"],
                              seconds_2=pair[1]["seconds"], repeatable=pair[0]["output_digest"]==pair[1]["output_digest"],
                              **{k:sum(r[k] for r in pair) for k in
                                 ("model_calls","checked_claims","unauthorized","unsupported","extra")}))
    return table


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    root=parser.parse_args().folder.resolve()
    rows=summarize(root)
    with (root/"coverage.csv").open("x",encoding="utf8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    for arm in ARMS:
        print(arm,dict(Counter(r["outcome"] for r in rows if r["arm"] == arm)))
