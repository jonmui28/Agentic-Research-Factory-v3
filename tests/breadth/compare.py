"""Compare two completed matrices and fail on per-case regressions."""
import argparse
import csv
import hashlib
from pathlib import Path

from run import ARMS, digest, frozen, matrix, tasks, write_new
from score import read, score
from references import answers


def compare(old, new):
    first, second = (read(p/"freeze.json") for p in (old,new))
    for field in ("tasks","matrix"):
        if first[field] != second[field]:
            raise ValueError("Non-comparable benchmark " + field)
    refs = answers()
    if (read(old/"references.json") != refs or read(new/"references.json") != refs
            or digest(tasks()) != second["tasks"] or second["sources"] != frozen()):
        raise ValueError("Changed answer keys, tasks or implementation")
    for name, fingerprint in second["benchmark"].items():
        if hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest() != fingerprint:
            raise ValueError("Changed benchmark file " + name)
    with (new/"review.csv").open(encoding="utf-8-sig") as f:
        reviews = {r["id"]:r for r in csv.DictReader(f)}
    rows = []
    for case,arm,n in matrix():
        key = f"{case}-{arm}-{n}"
        rows.append(score(new, key, reviews[key], refs))
    baseline = read(old/"scores.json")
    latest = read(new/"scores.json")
    regressions = []
    report = {}
    for arm in ARMS:
        results = [r for r in rows if r["arm"]==arm]
        changes = {}
        for case in refs:
            before = baseline[arm]["by_case"][case]
            after = sum(r["verified"] for r in results if r["case"]==case)
            if after != latest[arm]["by_case"][case]:
                raise ValueError("Saved summary disagrees with trial receipts")
            changes[case] = after-before
            if after < before:
                regressions.append(f"{arm}/{case}")
        report[arm] = dict(before=baseline[arm]["verified"], after=sum(r["verified"] for r in results),
                           changes=changes, calls=sum(r["model_calls"] for r in results))
    errors = [r["id"] for r in rows if r["status"] in ("failed","scope_violation")]
    return dict(arms=report, regressions=regressions, errors=errors)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("old",type=Path)
    parser.add_argument("new",type=Path)
    args = parser.parse_args()
    result = compare(args.old,args.new)
    write_new(args.new/"comparison.json",result)
    print(result)
    if result["regressions"] or result["errors"]:
        raise SystemExit(1)
