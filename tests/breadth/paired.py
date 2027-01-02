"""Counterfactual replay on the same proposed contracts, without live model calls."""
import argparse
import json
from pathlib import Path
import tempfile

from run import execute_fixture, frozen, model_roles, prepare, tasks, workflow, write_new
from score import passes, read
from references import answers


def replay(root, draft, case, rounds, ref, partial):
    prepare(root, tasks()[case], "adaptive")
    path = root / "research.json"
    spec = read(path)
    # No generated skills, execution history, observations or verdicts are copied.
    spec.update(skill_rounds=rounds, requirements=draft["requirements"],
                analysis=draft["analysis"], contrasts=draft["contrasts"])
    path.write_text(json.dumps(spec), encoding="utf-8")
    item = workflow.propose(root, partial=partial)
    result = dict(status=item["status"], blockers=item["plan"]["blockers"], matches_reference=False)
    if item["status"] == "proposed":
        state, artifacts = execute_fixture(root, item)
        result.update(matches_reference=state["status"] == "awaiting_review" and passes(case, artifacts, ref),
                      artifacts=artifacts)
    return result


def main(out):
    if read(out / "freeze.json")["sources"] != frozen():
        raise ValueError("Factory changed since live trials")
    results = []
    ref = answers()
    with model_roles.locked_agents(out / "agents.json"):
        for path in sorted(out.glob("*-adaptive-*/record.json")):
            record = read(path)
            draft = record.get("draft", {})
            if not any(r["capability"] == "calculation@1" for r in draft.get("requirements", [])):
                continue
            with tempfile.TemporaryDirectory() as tmp:
                row = dict(trial=record["id"], blueprint=record["blueprint"])
                for n in (0,2):
                    row[str(n)] = replay(Path(tmp)/str(n), draft, record["case"], n, ref, record["partial"])
                results.append(row)
    write_new(out / "paired.json", results)
    print(len(results), "paired calculations. Matches by skill budget",
          {n:sum(r[n]["matches_reference"] for r in results) for n in ("0","2")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    main(parser.parse_args().output.resolve())
