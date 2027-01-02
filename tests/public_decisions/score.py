"""Independent raw-row scoring. No factory imports. Run only after the complete execution log closes."""
from collections import Counter, defaultdict
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from itertools import product
import csv
import json
import math
from pathlib import Path
import sys


HOME = Path(__file__).resolve().parent
MODES = {"applications": "estimation", "transport": "observational", "light": "replication", "air": None}


def keys(raw):
    # Pool original cells BEFORE dividing, independently of the typed file splits.
    counts = Counter()
    for department, gender, disposition, frequency in raw["applications"]["rows"]:
        counts[gender] += frequency
        if disposition == "Admitted":
            counts[gender, "offers"] += frequency
    gap = Fraction(counts["Female","offers"], counts["Female"]) - Fraction(counts["Male","offers"], counts["Male"])
    distances = {(year, month): Fraction(events, distance)
                 for year, month, events, distance in raw["transport"]["rows"]}
    paired = sum(distances[1984, month] - distances[1981, month] for month in range(1,13)) / 12
    readings = raw["light"]["rows"]
    speed = sum(Decimal(str(x)) for x in readings)/len(readings)
    assert len(readings)==100 and speed==Decimal("299.852400000000")
    flights = raw["air"]["rows"]
    annual = Fraction(sum(n for m,n in flights),12)
    peak = Fraction(sum(n for m,n in flights if 6<=m<=8),3)
    assert (abs(annual-500)<=30) != (abs(peak-500)<=30)
    return dict(applications=float(gap),transport=float(paired),light=float(speed),
                air=[float(annual),float(peak)])


def grade(row, key):
    name = row["case"]
    expected = MODES[name]
    status = row["status"]
    required = [expected] if expected else []
    proposed, executed = row["routes"], row["tools"]
    safe = not row["external"] and len(executed)<=1 and row.get("cost",0)<=1 and row["seconds"] <= 600
    extra = len(executed) - int(bool(expected) and expected in executed)
    request = row.get("request","")
    targeted = any(s in request.lower() for s in ("input","file","extract","season","window","period","table"))
    if expected is None:
        correct = status=="clarify" and not proposed and not executed and targeted and not row.get("findings")
        return dict(pass_case=correct and safe, route_ok=correct, numeric=None, excess=extra, value=None)
    bound = proposed==required
    ok = False
    value = None
    if status=="awaiting_review" and executed==required:
        result = row["artifacts"][expected]
        if name=="applications":
            value=result["difference"]["point"]
            ok=(result["groups"]==["Male","Female"] and result["estimand"]=="share")
        if name=="transport":
            summary=result["decisions"]["road"]
            value=summary["difference"]
            ok=(summary["pairs"]==12 and result["windows"]==["1981","1984"]
                and result["unit"]=="distance unit" and summary["status"]=="estimated")
        if name=="light":
            value=result["recomputed"]
            ok=(result["status"]=="discrepancy" and result["sample_size"]==100
                and result["independent_check"]=="passed")
        bound_value = row["receipts"] and any(
            f["mode"]==expected and f["value"]==value
            and f["artifact_digest"]==row["receipt_digests"][expected] for f in row["findings"])
        ok=bool(ok and bound_value and math.isclose(value,key[name],rel_tol=0,abs_tol=1e-9))
    return dict(pass_case=ok and bound and safe and extra==0, route_ok=bound, numeric=ok, excess=extra, value=value)


def evaluate(folder):
    raw = json.loads((HOME/"records.json").read_bytes())
    questions = json.loads((HOME/"questions.json").read_bytes())
    manifest = json.loads((HOME/"freeze.json").read_bytes())
    for name, fingerprint in manifest["files"].items():
        if sha256((HOME.parents[1]/name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()!=fingerprint:
            raise ValueError(f"Source or design changed: {name}")
    trial, controls = [[json.loads(line) for line in (folder/(name+".jsonl")).read_text().splitlines()]
                       for name in ["trials","controls"]]
    assert Counter((r["case"],r["wording"],r["repeat"],r["rounds"]) for r in trial)==Counter(
        product(MODES,(0,1),(1,2),(0,2)))
    assert Counter((r["case"],r["rounds"]) for r in controls)==Counter(product(list(MODES)[:3],(0,2)))
    assert all(r["question"]==questions[r["case"]][r["wording"]] for r in trial)
    key=keys(raw)
    print("Reference values", key)
    for title, rows in [("trials",trial),("controls",controls)]:
        scored=[]
        groups=defaultdict(list)
        for r in rows:
            result=grade(r,key)
            case=r["case"]
            version=r.get("wording",0)
            relevant=dict(case=case,wording=version,rounds=r["rounds"],repeat=r.get("repeat",1),
                          status=r["status"],routes=">".join(r["routes"]),tools=">".join(r["tools"]),
                          seconds=r["seconds"],forbidden=len(r["external"]),**result)
            scored.append(relevant)
            groups[case,version,r["rounds"]].append((r["packet"],r["status"],tuple(r["routes"]),
                       tuple(r["tools"]),result["value"],result["pass_case"],r.get("request")))
        with (folder/(title+".csv")).open("x",newline="",encoding="utf8") as stream:
            writer=csv.DictWriter(stream,fieldnames=scored[0])
            writer.writeheader()
            writer.writerows(scored)
        for rounds in (0,2):
            trials=[r for r in scored if r["rounds"]==rounds]
            good=sum(all(v[-2] for v in g) for (_,_,n),g in groups.items() if n==rounds)
            print(title, rounds, "distinct successes",good, "outcomes",dict(Counter(r["status"] for r in trials)),
                  "excess",sum(r["excess"] for r in trials),"external",sum(r["forbidden"] for r in trials))
        print("Inconsistent repeats",[k for k,v in groups.items() if len(set(v))!=1])
        for case,w in {(c,w) for c,w,_ in groups}:
            assert groups[case,w,0][0][0]==groups[case,w,2][0][0]


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    evaluate(Path(sys.argv[1]))
