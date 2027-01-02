"""Two synthetic checks of the supported method family, outside the breadth score."""
import argparse
import json
from pathlib import Path

from run import execute_fixture, frozen, model_roles, prepare, workflow, workflow_compiler, write_new
from research_factory.skill_history import transfer, status

AUDITS = [
    ("factory", "defective components", [(240, 40, 4), (60, 20, 5), (100, 25, 1), (200, 50, 3)]),
    ("museum", "catalog labels with errors", [(120, 20, 2), (480, 60, 6), (350, 50, 15), (150, 30, 9)]),
]


def run(out):
    manifest = json.loads((out / "freeze.json").read_bytes())
    assert frozen() == manifest["sources"]
    results = []
    for name, topic, rows in AUDITS:
        question = f"How did the share of {topic} change between stocktake A and stocktake B?"
        context = ("The two bins exhaust each inventory. Each bin was sampled uniformly without replacement. "
                   "The binary audit used identical definitions. In order A bin 1, A bin 2, B bin 1, B bin 2, "
                   f"the triples (population, audited, positive) were {rows}. Use simultaneous 95% bounds "
                   "for B minus A. Limit claims to these inventories.")
        root = out / "controls" / name
        root.mkdir(parents=True)
        prepare(root, (question, context, {}), "develop")
        if results:
            transfer(out / "controls/factory", root, "share", "Test reviewer",
                     "Synthetic inventories with the same binary sampling design")
        with model_roles.locked_agents(out / "agents.json"):
            draft = workflow_compiler.discover(root)
            plan = workflow.propose(root, blueprint=draft["blueprint"], model=True)
            info = dict(name=name, blueprint=draft["blueprint"], plan=plan["digest"], status=plan["status"])
            if plan["status"] == "proposed":
                state, data = execute_fixture(root, plan)
                result = data["estimation"]
                expected = [sum(N*x/n for N,n,x in group)/sum(N for N,_,_ in group)
                            for group in [rows[:2], rows[2:]]]
                info.update(reference=expected, result=result, state=state["status"],
                            verified=all(abs(result[k]["point"] - x) < 1e-10
                                         for k,x in zip(["first","second"],expected)) and
                            result["independent_check"] == "passed" and result["groups"] == ["A", "B"])
            info["attempts"] = len(list(root.glob("plans/_skills/executable/*/attempt-*.json")))
            info["level"] = status(root, "share")["level"]
            results.append(info)
            write_new(root / "control.json", info)
            print(name, info["status"], info.get("verified"), info["attempts"], flush=True)
    if not all(r.get("verified") for r in results) or results[0]["result"]["skill"] != results[1]["result"]["skill"]:
        raise ValueError("Positive control failed")
    if results[1]["attempts"] != 0:
        raise ValueError("Expected reuse")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--live", action="store_true", required=True)
    run(parser.parse_args().output.resolve())
