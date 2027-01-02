"""Researcher-facing workflow commands, separate from legacy charter commands."""
import json
from pathlib import Path

from pydantic import ValidationError

from . import workflow, workflow_tools
from .planning import read_request, draft_design
from .research_project import load, request_for_planning, scaffold


def handle(args):
    root = args.project_dir.expanduser().resolve()
    action = args.workflow_command
    if action == "init":
        scaffold(root, read_request(args.request), args.author)
        return {"manifest": str(root / "research.json")}
    if action == "tools":
        return workflow_tools.inventory()
    if action in ("skill-status", "import-skill"):
        from .skill_history import status, transfer
        if action == "skill-status":
            return status(root, args.estimand)
        return transfer(args.from_project.resolve(), root, args.estimand, args.reviewer, args.note)
    if action == "discover":
        from .workflow_compiler import discover
        return discover(root)
    if action == "map":
        project = load(root)
        workflow_tools.require(project, ["model", "network"])
        request = request_for_planning(root)
        path, design = draft_design(request, [], None, root, planning_only=True,
                                    goal=project.goal, skill_rounds=args.rounds)
        return {"status": design["status"], "record": str(path)}
    if action == "plan":
        return workflow.propose(root, blueprint=args.blueprint, model=args.model_developer, partial=args.partial)
    if action == "approve":
        return workflow.approve(root, args.digest, args.reviewer, args.note)
    if action == "run":
        return workflow.run(root, args.digest, args.limit)
    if action == "review":
        return workflow.review(root, args.digest, args.reviewer, args.verdict, args.note, args.evidence_digest)
    raise ValueError("Unknown workflow action.")


def execute(args):
    try:
        result = handle(args)
    except ValidationError as exc:
        fields = [".".join(map(str, item["loc"])) for item in exc.errors(include_input=False)]
        raise ValueError(f"Invalid workflow fields {fields}. Check the project and source schemas.") from None
    except FileNotFoundError as exc:
        raise ValueError("Missing workflow input, plan or dependency. Check project-relative paths.") from exc
    except (KeyError, TypeError) as exc:
        raise ValueError("Malformed workflow record or missing dependency.") from exc
    print(json.dumps(result, indent=2, allow_nan=False))
    return 2 if result.get("status") in ("blocked", "needs_clarification") else 0


def add_parser(commands):
    parser = commands.add_parser("workflow", help="Compile, approve and review independent research projects.")
    actions = parser.add_subparsers(dest="workflow_command", required=True)
    for name in ("init", "tools", "map", "discover", "plan", "approve", "run", "review",
                 "skill-status", "import-skill"):
        sub = actions.add_parser(name)
        sub.add_argument("--project-dir", type=Path, default=Path.cwd())
        if name == "init":
            sub.add_argument("--request", type=Path, required=True)
            sub.add_argument("--author", required=True)
        if name == "map":
            sub.add_argument("--rounds", type=int, choices=range(1, 5), default=2)
        if name == "plan":
            sub.add_argument("--blueprint")
            sub.add_argument("--partial", action="store_true", help="Defer independent missing-evidence questions.")
            sub.add_argument("--model-developer", action="store_true")
        if name in ("approve", "run", "review"):
            sub.add_argument("--digest", required=True)
        if name in ("skill-status", "import-skill"):
            sub.add_argument("--estimand", required=True, choices=("share", "total"))
        if name == "import-skill":
            sub.add_argument("--from-project", type=Path, required=True)
        if name in ("approve", "review", "import-skill"):
            sub.add_argument("--reviewer", required=True)
            sub.add_argument("--note", required=True)
        if name == "run":
            sub.add_argument("--limit", type=int, default=6)
        if name == "review":
            sub.add_argument("--verdict", required=True, choices=("accept", "revise", "reject"))
            sub.add_argument("--evidence-digest", required=True)
        sub.set_defaults(handler=execute)
