"""Closed operation registry. No user-provided command, callable or import."""
import importlib.util
import shutil
from dataclasses import asdict, dataclass

from . import generic_campaign as campaigns, tracking
from .approval import sha256_file
from .research_project import inside, digest


@dataclass(frozen=True)
class Tool:
    operation: str
    input_schema: str
    output_schema: str
    effect: str
    version: int = 1


TOOLS = {t.operation: t for t in (
    Tool("screen", "corpus", "coverage", "read local documents and extraction records"),
    Tool("statistics", "panel|scenarios|reference|survey", "estimates|power|comparison|contrast", "compute locally"),
    Tool("campaign", "charter", "campaign", "execute approved Python code"),
    Tool("remote", "charter", "campaign", "stage inputs and submit approved SSH job"),
    Tool("tracking", "result", "run", "record artifacts in MLflow"),
    Tool("model", "question", "advice", "external model consultation"),
    Tool("network", "request", "response", "external data transfer"),
)}


def inventory():
    available = {"git": bool(shutil.which("git")), "R": bool(shutil.which("Rscript")),
                 "tracking": importlib.util.find_spec("mlflow") is not None,
                 "remote": bool(shutil.which("ssh")), "model": bool(shutil.which("codex"))}
    return {k: {**asdict(v), "available": available.get(k, True)} for k, v in TOOLS.items()} | {
        k: {"available": available[k], "execution": "discovery only"} for k in ("git", "R")}


def require(project, operations):
    available = inventory()
    for op in operations:
        if op not in TOOLS or op not in project.allow:
            raise ValueError(f"Permission required for {op}.")
        if not available[op]["available"]:
            raise ValueError(f"Missing {op} dependency. Configure it or select a local alternative.")


def campaign_files(root, stage):
    config = inside(root, "research-factory.toml")
    path = inside(root, stage.source)
    charter = campaigns.load_charter(path, root)
    state = inside(root, f"runs/_campaigns/{charter['charter_id']}")
    if state.exists():
        inside(state, "events.jsonl")
    policy = charter["policy"]["type"]
    if (stage.mode == "fixed") != (policy == "fixed_schedule"):
        raise ValueError("Workflow and charter policies disagree.")
    if bool(stage.target) != bool(charter.get("execution")):
        raise ValueError("The SSH profile must match charter execution.")
    ops = ["campaign", "tracking"]
    if stage.target:
        from .ssh_campaign import read_target
        read_target(inside(root, stage.target))
        ops.extend(["remote", "network"])
    if policy == "codex_exec":
        ops.extend(["model", "network"])
    destination = tracking.project_tracking(root)
    if destination:
        ops.append("network")
    for event in campaigns._events(root, charter):
        uri = event.get("mlflow_tracking_uri")
        if uri and (not destination or uri != destination.uri):
            raise ValueError("Unapproved tracking destination in campaign history.")
    if charter["budget"]["max_new_measurements"] > stage.cost:
        raise ValueError("Allocate at least one cost unit per authorized measurement.")
    return sorted(set(ops)), {"files": campaigns._fingerprints(root, charter), "config": sha256_file(config),
                              "tracking_destination": digest(destination.uri) if destination else None}


def measure(root, stage):
    path = inside(root, stage.source)
    if stage.target:
        from . import ssh_campaign
        status = ssh_campaign.run(path, root, ssh_campaign.read_target(inside(root, stage.target)))
    else:
        status = campaigns.run_campaign(path, root, stage.cost)
    if status["status"] != "complete":
        raise ValueError(f"Campaign requires review ({status['status']}).")
    return {k: status[k] for k in ("status", "charter_id", "total_measurements", "completed_steps", "best_objective")}


def dispatch(root, project, step, data, checkpoint):
    from . import workflow_science as science
    require(project, step["operations"])
    stage = step["stage"]
    if stage.mode == "estimation":
        from .executable_skills import apply_verified
        return apply_verified(root, data, step["program_digest"])
    if stage.mode in ("adaptive", "fixed"):
        ops, _ = campaign_files(root, stage)
        if ops != step["operations"]:
            raise ValueError("Changed execution boundary.")
        return measure(root, stage)
    if stage.mode == "simulation":
        return science.simulate(data, checkpoint)
    if stage.mode == "replication":
        return science.replicate(data, checkpoint.parent)
    if stage.mode == "observational":
        return science.analyze(data)
    if stage.mode == "evidence":
        return science.synthesize(data)
    raise ValueError("No tool for this stage.")
