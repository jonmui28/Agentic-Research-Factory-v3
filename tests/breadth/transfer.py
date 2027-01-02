"""Additional synthetic transfer probes. Do not pool them with the original matrix."""
import argparse
import math
from pathlib import Path

from run import execute_fixture, frozen, model_roles, prepare, workflow, workflow_compiler, write_new
from score import read

BRIEFS = {
    "fleet": (
        "How many litres of diesel did this fleet use per 100 km across both vans together?",
        "Two vans logged 24 and 72 litres while driving 400 and 800 km respectively. "
        "Both records cover the full reporting window. Give a fleet value and state its limits.",
        {"log": [{"litres":24, "km":400},{"litres":72, "km":800}]}),
    "print": (
        "How many completed books can we report per staff hour for this print shop?",
        "The shop finished 720 books last week. Staff hours were never recorded. "
        "Use the shop's records only. No other data can be obtained.",
        {"production": {"books":720}}),
    "recycling": (
        "What fraction of the material delivered reached the customer as finished product?",
        "The ledger uses kilograms. Of 750 kg received, 45 kg were diverted and 15 kg "
        "were lost during processing. The customer took the remainder. Return a fraction between zero and one.",
        {"ledger":{"delivery":{"kg":750},"losses":{"diverted":45,"process":15}}}),
}


def main(root):
    if read(root / "freeze.json")["sources"] != frozen():
        raise ValueError("Factory changed")
    with model_roles.locked_agents(root / "agents.json"):
        for key, task in BRIEFS.items():
            target = root / "transfer" / key
            target.mkdir(parents=True)
            prepare(target, task, "develop")
            draft = workflow_compiler.discover(target)
            record = dict(draft=draft["proposal"], key=key, verified=False)
            try:
                plan = workflow.propose(target, blueprint=draft["blueprint"], model=True)
                record.update(status=plan["status"],blockers=plan["plan"]["blockers"])
                if key == "print":
                    record["verified"] = plan["status"] == "blocked" and any(
                        r["status"] in ("requires_evidence","infeasible") for r in plan["plan"]["requirements"])
                elif plan["status"] == "proposed":
                    state, artifacts = execute_fixture(target,plan)
                    record["artifacts"] = artifacts
                    result = artifacts.get("calculation",{})
                    expected = {"fleet":8,"recycling":0.92}[key]
                    record["verified"] = (state["status"] == "awaiting_review"
                        and result.get("independent_check") == "passed"
                        and any(math.isclose(v, expected) for v in result.get("values",{}).values()))
            except ValueError as exc:
                record.update(status="invalid", detail=str(exc)[:250])
            write_new(target/"result.json",record)
            print(key,record["status"],record["verified"],flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output",type=Path)
    parser.add_argument("--live",action="store_true",required=True)
    main(parser.parse_args().output.resolve())
