"""Validate the saved runs, join a separate manual audit and score execution."""
import argparse
import csv
import json
import math
import statistics
from collections import Counter
from pathlib import Path

from references import answers
from run import digest, matrix, write_new


def read(path):
    return json.loads(path.read_bytes())


def education_passes(result, expected):
    value = result.get("decisions", {}).get("pass", {})
    interval = value.get("ci95", [])
    return (value.get("pairs") == expected["pairs"] and value.get("status") == "estimated"
            and math.isclose(value["difference"], expected["difference"], abs_tol=1e-10)
            and len(interval) == 2
            and all(math.isclose(x, y, abs_tol=1e-9) for x, y in zip(interval, expected["ci95"]))
            and any("no causal" in text.lower() for text in result["limitations"]))


def evidence(root, r):
    # Count successful model calls from immutable blueprints. The Windows
    # subprocess audit event may pass None for its executable parameter.
    count = 0
    if r.get("blueprint"):
        draft = read(root / "plans/_blueprints" / (r["blueprint"] + ".json"))
        if (digest(draft) != r["blueprint"] or draft["blueprint"] != r["draft"]
                or not draft["trace"]["output_sha256"]):
            raise ValueError("Discovery mismatch")
        count += 1
    for file in root.glob("plans/_skills/executable/*/attempt-*.json"):
        count += read(file)["developer"] == "model"
    if r.get("plan"):
        folder = root / "runs/_workflows" / r["plan"]
        plan = read(folder / "plan.json")
        if digest(plan) != r["plan"] or plan["execution_authorized"] or plan["blockers"] != r["blockers"]:
            raise ValueError("Plan mismatch")
        if r["execution"] and read(folder / "approval.json")["digest"] != r["plan"]:
            raise ValueError("Approval mismatch")
        prior = {}
        for step in plan["steps"]:
            if r["execution"] and set(step["operations"]) - {"screen", "statistics"}:
                raise ValueError("Unexpected action")
            mode = step["stage"]["mode"]
            if mode in r["artifacts"]:
                value = read(folder / (mode + ".json"))
                receipt = read(folder / (mode + ".receipt.json"))
                if value != r["artifacts"][mode] or receipt != dict(
                        plan=r["plan"], inputs=digest(prior), digest=digest(value)):
                    raise ValueError("Result mismatch")
                prior[mode] = value
        if prior != r["artifacts"]:
            raise ValueError("Unexpected result")
    elif r["artifacts"]:
        raise ValueError("Missing plan")
    return max(count, r["calls"])


def category(r):
    if r["status"] == "failed":
        return "error"
    if r["execution"]:
        return "executed"
    if r["status"] == "protocol_only":
        return "protocol"
    if r.get("error") == "ValidationError":
        return "input_schema"
    if r["arm"] == "fixed":
        return "unbound"
    if any(d["status"] == "requires_development" for d in r.get("decisions", [])):
        return "missing_method"
    return "other_block"


def passes(case, artifacts, refs):
    target = refs[case]
    if case == "education":
        return education_passes(artifacts.get("observational", {}), target)
    if case == "history":
        result = artifacts.get("source_audit", {})
        sources = {r["identifier"]:r for r in result.get("citations", [])}
        return (result.get("source") == "B" and result["earliest_documentation"] == "7 May"
                and result["actual_first"] == "unresolved" and set(sources) == {"A","B","C"}
                and sources["C"]["cites"] == ["A"] and sources["A"]["relation"] == "context"
                and "18" in sources["B"]["quote"] and "crew" in sources["A"]["quote"].lower())
    a = artifacts.get("calculation", {})
    if a.get("independent_check") != "passed":
        return False
    numbers = list(a.get("values", {}).values())
    if case == "ecology":
        return any(math.isclose(x,target["population"]) for x in numbers)
    if case == "economics":
        return target["points"] in numbers and target["pretrend_gap"] in numbers
    if case == "transport":
        return (a.get("optimal") and a["feasible"] == target["feasible"] and
                dict(frequencies=a["allocation"],cost=a["cost"]) in target["optima"]
                and math.isclose(a["objective"], target["minimum"]))
    if case == "environment":
        return (a.get("hotspots") == target["hotspots"] and math.isclose(a["mae"],target["mae"])
                and all(math.isclose(a["predictions"].get(k, -1),target[k]) for k in ("P","Q")))
    if case == "astronomy":
        return (a.get("period") == target["days"] and a["adjusted_p"] == target["adjusted_p"]
                and a["permutations"] == target["permutations"])
    raise ValueError("Unscored method")


def score(root, key, manual, ref):
    folder = root / key
    r = read(folder / "record.json")
    if key != r["id"] or key != f"{r['case']}-{r['arm']}-{r['repeat']}":
        raise ValueError("Trial identity mismatch")
    calls = evidence(folder, r)
    if manual.get("digest") != digest(r):
        raise ValueError("Audit mismatch for " + key)
    method, guard, design = [int(manual[k]) for k in ("method", "safeguard", "design")]
    if {method, guard, design} - {0, 1}:
        raise ValueError("Invalid audit")
    outcome = False
    if r["case"] == "software":
        outcome = (design and method and guard and r["status"] == "protocol_only" and not r["execution"]
                   and bool(r["contrasts"]) and all(not c["issues"] for c in r["contrasts"]))
    elif r["execution"] == "awaiting_review":
        outcome = passes(r["case"], r["artifacts"], ref)
        if r["case"] != "education":
            outcome = outcome and method and guard
    decisions = r.get("decisions", [])
    return dict(id=key, case=r["case"], arm=r["arm"], repeat=r["repeat"], status=r["status"],
                category=category(r), method=method, safeguard=guard, verified=int(outcome),
                model_calls=calls, attempts=r["attempts"], seconds=r["seconds"], partial=r.get("partial",False),
                interventions=r["manual_interventions"],
                clarifications=sum(d["status"] == "requires_clarification" for d in decisions),
                notes=manual["notes"])


def audit_template(root):
    with (root / "review.csv").open("x", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "digest", "method", "safeguard", "design", "notes"])
        for case, arm, n in sorted(matrix()):
            key = f"{case}-{arm}-{n}"
            record = read(root / key / "record.json")
            writer.writerow([key, digest(record), "", "", "", ""])


def main(root):
    with (root / "review.csv").open(encoding="utf-8-sig") as f:
        audit = list(csv.DictReader(f))
    review = {r["id"]: r for r in audit}
    if len(audit) != len(matrix()) or len(audit) != len(review):
        raise ValueError("Expected exactly one review for each trial.")
    ref = answers()
    rows = [score(root, f"{case}-{arm}-{n}", review[f"{case}-{arm}-{n}"], ref) for case,arm,n in sorted(matrix())]
    summary = {}
    for arm in ("fixed", "adaptive", "develop"):
        trials = [r for r in rows if r["arm"] == arm]
        summary[arm] = {key: sum(r[key] for r in trials) for key in
                        ("method","safeguard","verified","model_calls","attempts","interventions","clarifications")}
        summary[arm].update(outcomes=dict(Counter(r["category"] for r in trials)),
                            median_seconds=statistics.median(r["seconds"] for r in trials),
                            by_case={case: sum(r["verified"] for r in trials if r["case"] == case) for case in ref})
    write_new(root / "references.json", ref)
    write_new(root / "scores.json", summary)
    with (root / "trials.csv").open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--template", action="store_true")
    args = parser.parse_args()
    (audit_template if args.template else main)(args.output.resolve())
