"""Turn one accepted retrospective proposal into a reviewed Locust follow-up."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

from .scientific_goal import goal_constraints
from . import analysis_contract, baseline_checks, csv_schema, locust_python, planning, proposals, scientific_verification
from .approval import sha256_file
from .measurement_tracking import publish_reviewed_result
from .model_roles import invoke_role, save_role_record
from .quantitative_checks import calculation_digest
from .role_contracts import Decision, ResearchRequest
from .ssh_campaign import read_target


def _read(path):
    return json.loads(path.read_bytes())


def _accepted_proposal(path):
    record = _read(path)
    snapshot = proposals.read_replay(path.with_name("evidence.json"))
    if record["snapshot_sha256"] != proposals._digest(snapshot):
        raise ValueError("Use a completed proposal with accepted analysis and matching evidence.")
    if record["status"] == "repair_only":
        proposals.checked_repair(record, snapshot)
    elif record["status"] != "ready_for_review" or record.get("analysis_review", {}).get("verdict") != "accept":
        raise ValueError("Use a completed proposal with accepted analysis and matching evidence.")
    decision = Decision.model_validate(record["decision"]).model_dump(mode="json")
    known_ids = {item.id for item in snapshot.evidence}
    proposals._check_decision(decision, snapshot, known_ids, open_proposals=True)
    method = decision["method_proposal"]
    if (decision["action"] != "propose" or method is None or snapshot.remaining_measurements < 1
            or method["measurement_cost"] not in {0, 1}):
        raise ValueError("The follow-up needs an open method and one available analysis job.")
    return snapshot, record, decision


def prepare(proposal, data, description, profile, folder, *, design_passes=3, reference_code=None, checks=None,
            verification_path=None, reviewed_design=None, continuity_path=None, csv_metadata=None):
    snapshot, record, decision = _accepted_proposal(proposal)
    if record["status"] == "repair_only" and reviewed_design is None:
        raise ValueError("Supply the exact reviewed repair design for this unresolved proposal.")
    if data.name.casefold() in {"compute.py", "request.json", "results.json", "job.json", "profile.json", "binding.json",
                                analysis_contract.SOURCE}:
        raise ValueError("Use a distinct name for the input data file.")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", data.name) or data.stat().st_size > 90_000_000:
        raise ValueError("Use a simple data filename and an input smaller than 90 MB.")
    if not description.strip():
        raise ValueError("Describe what the supplied data file contains.")
    if csv_metadata is not None and data.suffix.casefold() != ".csv":
        raise ValueError("CSV schema metadata applies to CSV inputs.")
    target = read_target(profile)
    binding_path = folder / "binding.json"
    prior_binding = _read(binding_path) if binding_path.is_file() else None
    binding = {"proposal_sha256": sha256_file(proposal), "snapshot_sha256": proposals._digest(snapshot),
               "data_sha256": sha256_file(data), "data_name": data.name,
               "description": description, "minutes": target["minutes"]}
    if checks is not None:
        binding["baseline_checks"] = baseline_checks.resolve_checks(checks, snapshot)
    continuity = analysis_contract.load(continuity_path) if continuity_path else None
    if continuity is not None:
        if reference_code is not None or checks is not None:
            raise ValueError("The analysis contract already supplies the reference code and baseline checks.")
        if continuity.data_sha256 != binding["data_sha256"]:
            raise ValueError("The follow-up data differs from the frozen baseline data.")
        binding["analysis_contract_sha256"] = sha256_file(continuity_path)
        binding["baseline_source_sha256"] = continuity.source_sha256
        binding["baseline_checks"] = [check.model_dump(mode="json") for check in continuity.checks]
    verification = scientific_verification.specification(verification_path, data.name) if verification_path else None
    schema = None
    if (data.suffix.casefold() == ".csv"
            and (prior_binding is None or "csv_schema" in prior_binding or csv_metadata is not None)):
        schema = csv_schema.read(data, csv_metadata)
        if continuity is not None and continuity.csv_schema is not None:
            original_schema = continuity.csv_schema.model_dump(mode="json", exclude_none=True)
            if [item["name"] for item in original_schema["columns"]] != [item["name"] for item in schema["columns"]]:
                raise ValueError("The input CSV header differs from the baseline contract.")
            if csv_metadata is not None and original_schema != schema:
                raise ValueError("CSV schema metadata differs from the baseline contract.")
            schema = original_schema
        binding["csv_schema"] = schema
    if verification is None and (schema is not None or continuity is not None):
        binding["csv_worker_sha256"] = sha256_file(scientific_verification.WORKER)
    if verification is not None:
        if data.name.casefold() in {scientific_verification.SCRIPT, scientific_verification.SUITE}:
            raise ValueError("Use a data filename distinct from the verification inputs.")
        binding["scientific_verification"] = verification
    if reference_code is not None:
        if reference_code.suffix != ".py" or reference_code.stat().st_size > 70_000:
            raise ValueError("Use a Python reference file no larger than 70 KB.")
        binding["reference_code_sha256"] = sha256_file(reference_code)
    if reviewed_design is not None:
        binding["reviewed_design_sha256"] = sha256_file(reviewed_design)
        checked_design = verification.get("design_sha256") if verification is not None else None
        if checked_design is not None and checked_design != binding["reviewed_design_sha256"]:
            raise ValueError("The scientific checks must use the same reviewed design used to draft them.")
    folder.mkdir(parents=True, exist_ok=True)
    if prior_binding is not None and prior_binding != binding:
        raise ValueError("This follow-up folder belongs to a different proposal or data file.")
    save_role_record(binding_path, binding)
    if continuity is not None:
        shutil.copyfile(continuity_path, folder / analysis_contract.MANIFEST)
        if sha256_file(folder / analysis_contract.MANIFEST) != binding["analysis_contract_sha256"]:
            raise ValueError("The analysis contract changed during preparation.")
    method = decision["method_proposal"]["description"]
    scope = (f"Use only the supplied file {data.name}. {description} Use installed NumPy and SciPy, one CPU "
             f"and at most {target['minutes']} minutes on Locust. Collect zero new observations. Count the entire "
             "retrospective analysis as one compute job. Use no network or other files. Respect the previous "
             "analysis's scope. Specify what result would change or preserve its conclusion, and report "
             "inconclusive results when appropriate.")
    if reference_code is not None:
        scope += (" Preserve the original analysis model, calibration, cohort, and numerical estimand when "
                  "varying the proposed scientific factor. Verify the baseline point and other previously "
                  "computed scenarios as controls before interpreting new contrasts.")
    if verification is not None:
        scope += (" As part of review, state the scientific invariants and conditions requiring an unresolved result. "
                  "The coordinator has declared independent scientific fixtures. The same program must obey the "
                  "reviewed method for every input using the documented schema.")
    if "baseline_checks" in binding:
        declared = binding["baseline_checks"]
        scope += (" Recompute the predeclared baseline metrics on the unchanged baseline scenario using the "
                  "same estimator and inputs. Return those finite numeric values in a separate baseline_observations "
                  "object keyed by the declared names. The runner compares them with the prior evidence. "
                  f"Declared metric keys: {json.dumps([check['key'] for check in declared])}")
    if continuity is not None:
        scope += (" Follow the frozen analysis contract for the original cohort and estimator. Reuse the "
                  "approved baseline_analysis.py module where useful. Use the same analysis path for baseline "
                  "and changed scenarios where possible. Identify what you varied and what you held fixed. "
                  "Build derived groups from the original rules in the contract and source. Keep expected "
                  "benchmark values out of the implementation.")
    design_path = folder / "design.json"
    if reviewed_design is not None and not design_path.exists():
        shutil.copyfile(reviewed_design, design_path)
    if design_path.exists():
        design = _read(design_path)
    else:
        context = {"original_question": snapshot.question, "rationale": decision["rationale"],
                   "expected_outcomes": decision["expected_outcomes"], "prior_analysis": proposals.follow_up_context(record)}
        context["prior_designs"] = [item.details for item in snapshot.evidence
                                    if item.kind == "diagnostic" and "primary_metric" in item.details]
        if continuity is not None:
            context["analysis_contract"] = continuity.handoff()
        constraints = [scope, *goal_constraints(snapshot.context)]
        constraints.extend(proposals.final_experiment_constraints(snapshot.question, snapshot.remaining_measurements, 1))
        request = ResearchRequest(question=method, context=json.dumps(context, ensure_ascii=False),
                                  constraints=constraints)
        _, design = planning.draft_design(request, [], 1, folder, max_iterations=design_passes)
        save_role_record(design_path, design)
    if record["status"] == "repair_only":
        accepted = record["iterations"][-1]
        if design.get("design") != accepted["design"] or design.get("review") != accepted["review"]:
            raise ValueError("Only the originally reviewed repair design can be prepared.")
    design_digest = sha256_file(design_path)
    if ((reviewed_design is not None and design_digest != binding["reviewed_design_sha256"])
            or (verification is not None and verification.get("design_sha256", design_digest) != design_digest)):
        raise ValueError("The scientific checks must use the same reviewed design used to draft them.")
    if reviewed_design is not None and (design["status"] != "ready_for_review" or design.get("review", {}).get("verdict") != "ready"):
        raise ValueError("Use a reviewed design with a ready verdict.")
    if design["status"] != "ready_for_review":
        print(json.dumps({"status": design["status"], "design": str(design_path)}))
        return 2

    job = folder / "job"
    job.mkdir(exist_ok=True)
    path = job / "compute.py"
    if not path.exists():
        directions = (f"{scope} Implement the reviewed design. Read the request JSON at argv[1]. Write only the "
                      "output JSON at argv[2], with schema_version 1, the same measurement_id, a flat observations "
                      "object of finite numbers, and optional compact details with diagnostics and uncertainty. "
                      "Use a fixed seed where needed, report dependency versions, limit output to 64 KiB, and "
                      "include a bounded work deadline. Omit plots, row dumps, and any network or process access.")
        payloads = {"directions.txt": directions, "reviewed-design.json": json.dumps(design["design"]),
                    "design-review.json": json.dumps(design["review"]), "decision.json": json.dumps(decision)}
        if schema is not None:
            payloads["csv-schema.json"] = json.dumps(schema)
        if reference_code is not None:
            baseline = reference_code.read_bytes()
            if hashlib.sha256(baseline).hexdigest() != binding["reference_code_sha256"]:
                raise ValueError("The baseline implementation changed during preparation.")
            payloads["baseline-implementation.py"] = baseline.decode("utf-8")
        if continuity is not None:
            baseline = continuity_path.with_name(analysis_contract.SOURCE).read_bytes()
            if hashlib.sha256(baseline).hexdigest() != continuity.source_sha256:
                raise ValueError("The baseline implementation changed during preparation.")
            payloads[analysis_contract.MANIFEST] = json.dumps(continuity.handoff(), ensure_ascii=False)
            payloads[analysis_contract.SOURCE] = baseline.decode("utf-8")
        sources = [{"path": name, "content": content, "sha256": hashlib.sha256(content.encode()).hexdigest()}
                   for name, content in payloads.items()]
        trace = {}
        try:
            draft = invoke_role("measurement_integrator", {"sources": sources}, trace)
            compile(draft["script"], "compute.py", "exec")
        finally:
            save_role_record(folder / "code-trace.json", trace)
        with path.open("x", encoding="utf-8", newline="\n") as file:
            file.write(draft["script"])
    shutil.copyfile(data, job / data.name)
    if sha256_file(job / data.name) != binding["data_sha256"]:
        raise ValueError("The input data changed while preparing the job.")
    save_role_record(job / "profile.json", target)
    identifier = "follow-up-" + binding["proposal_sha256"][:16]
    request = {"schema_version": 1, "measurement_id": identifier,
               "inputs": {"data_file": data.name, "proposal_sha256": binding["proposal_sha256"],
                          "design_sha256": sha256_file(design_path)}}
    if "baseline_checks" in binding:
        request["inputs"]["baseline_checks_sha256"] = calculation_digest(binding["baseline_checks"])
    if verification is not None:
        scientific_verification.stage(verification_path, verification, job)
        request["inputs"]["scientific_verification_sha256"] = calculation_digest(verification)
    elif schema is not None or continuity is not None:
        shutil.copyfile(scientific_verification.WORKER, job / scientific_verification.SCRIPT)
        if sha256_file(job / scientific_verification.SCRIPT) != binding["csv_worker_sha256"]:
            raise ValueError("The CSV worker changed while preparing the job.")
    if schema is not None:
        request["inputs"]["csv_schema"] = schema
    if continuity is not None:
        shutil.copyfile(continuity_path.with_name(analysis_contract.SOURCE), job / analysis_contract.SOURCE)
        if sha256_file(job / analysis_contract.SOURCE) != continuity.source_sha256:
            raise ValueError("The baseline implementation changed while staging.")
        request["inputs"]["analysis_contract_sha256"] = binding["analysis_contract_sha256"]
    save_role_record(job / "request.json", request)
    save_role_record(job / "job.json", _manifest(identifier, data.name, verification, csv_contract=schema,
                                                continuity=continuity is not None))
    print(json.dumps({"status": "awaiting_code_approval", "job": str(job / "job.json"), "plan_id": identifier}, indent=2))
    return 0


def _manifest(identifier, data_name, verification, *, csv_contract=None, continuity=False):
    wrapped = verification is not None or csv_contract is not None or continuity
    extra_inputs = (scientific_verification.inputs(verification) if verification is not None
                    else ["compute.py"] if wrapped else [])
    if continuity:
        extra_inputs.append(analysis_contract.SOURCE)
    return {"schema_version": 1, "plan_id": identifier,
            "script": scientific_verification.SCRIPT if wrapped else "compute.py",
            "inputs": [data_name, "request.json", *extra_inputs],
            "args": ["request.json", "results.json"], "outputs": ["results.json"]}


def _checked_job(proposal, folder, job):
    snapshot, record, decision = _accepted_proposal(proposal)
    binding = _read(folder / "binding.json")
    if binding["proposal_sha256"] != sha256_file(proposal) or binding["snapshot_sha256"] != proposals._digest(snapshot):
        raise ValueError("The prior proposal or its evidence differs from the prepared follow-up.")
    manifest, profile = job / "job.json", job / "profile.json"
    plan, _, _, fingerprint = locust_python._read_job(manifest, profile)
    request = _read(job / "request.json")
    design_path = folder / "design.json"
    suffix = "-repair" if job.name == "job-repair" else ""
    identifier = "follow-up-" + binding["proposal_sha256"][:16] + suffix
    checks = binding.get("baseline_checks")
    checks_digest = calculation_digest(checks) if checks is not None else None
    verification = binding.get("scientific_verification")
    verification_digest = calculation_digest(verification) if verification is not None else None
    schema = binding.get("csv_schema")
    contract_digest = binding.get("analysis_contract_sha256")
    if (plan != _manifest(identifier, binding["data_name"], verification, csv_contract=schema,
                         continuity=contract_digest is not None)
            or _read(design_path)["status"] != "ready_for_review"
            or fingerprint["target"]["minutes"] != binding["minutes"]
            or request["inputs"]["design_sha256"] != sha256_file(design_path)
            or request["inputs"]["proposal_sha256"] != binding["proposal_sha256"]
            or request["inputs"].get("data_file") != binding["data_name"]
            or request["inputs"].get("csv_schema") != schema
            or ((schema is not None or contract_digest is not None) and verification is None
                and fingerprint["inputs"].get(scientific_verification.SCRIPT) != binding["csv_worker_sha256"])
            or request["inputs"].get("analysis_contract_sha256") != contract_digest
            or (contract_digest is not None and
                (sha256_file(folder / analysis_contract.MANIFEST) != contract_digest
                 or fingerprint["inputs"].get(analysis_contract.SOURCE) != binding["baseline_source_sha256"]))
            or request["inputs"].get("baseline_checks_sha256") != checks_digest
            or request["inputs"].get("scientific_verification_sha256") != verification_digest
            or (verification is not None and not scientific_verification.staged_matches(job, verification))
            or (verification is not None
                and verification.get("design_sha256", request["inputs"]["design_sha256"]) != request["inputs"]["design_sha256"])
            or fingerprint["inputs"].get(binding["data_name"]) != binding["data_sha256"]
            or request["measurement_id"] != plan["plan_id"]):
        raise ValueError("The approved job inputs differ from the prepared decision or design.")
    key = hashlib.sha256(json.dumps(fingerprint, sort_keys=True).encode()).hexdigest()[:16]
    result = job / f"locust-{plan['plan_id']}-{key}" / "results.json"
    return snapshot, record, decision, binding, identifier, result, fingerprint["inputs"]["compute.py"]


def finish(proposal, folder):
    job = folder / "job-repair"
    if not (job / "job.json").is_file():
        job = folder / "job"
    snapshot, record, decision, binding, identifier, result, script_hash = _checked_job(proposal, folder, job)
    locust_python.command(argparse.Namespace(job=job / "job.json", ssh_profile=job / "profile.json", locust_action="run"))
    return _finish_result(snapshot, record, decision, folder, result, identifier, binding.get("baseline_checks"),
                          binding.get("scientific_verification"), _saved_handoff(folder, binding),
                          script=_review_source(job / "compute.py", identifier, script_hash))


def _saved_handoff(folder, binding):
    if "analysis_contract_sha256" in binding:
        return analysis_contract.AnalysisContract.model_validate_json(
            (folder / analysis_contract.MANIFEST).read_bytes()).handoff()
    return None


def repair(proposal, folder):
    first = folder / "job"
    _, _, _, binding, _, result, _ = _checked_job(proposal, folder, first)
    if not result.is_file() or not ({"scientific_verification", "csv_schema", "analysis_contract_sha256"} & binding.keys()):
        raise ValueError("A repair needs a collected verification or CSV result from the first approved job.")
    manifest, _, _, fingerprint = locust_python._read_job(first / "job.json", first / "profile.json")
    if (_read(locust_python._approval_path(first / "job.json")) != fingerprint
            or _read(result.with_name("_receipt.json"))["outputs"]["results.json"] != sha256_file(result)):
        raise ValueError("The first result does not match the approved job and receipt.")
    recorded = _read(result)
    failure = recorded.get("scientific_verification", recorded.get("execution_failure", {}))
    if failure.get("status") != "failed" and "analysis_contract_sha256" in binding:
        verification = baseline_checks.compare_checks(binding["baseline_checks"], recorded.get("baseline_observations"))
        if verification["status"] == "failed":
            failure = {"status": "failed", "reason": "baseline_check_failed",
                       "metrics": [{"key": row["key"], "actual": row["actual"]}
                                   for row in verification["checks"] if not row["passed"]]}
    if failure.get("status") != "failed":
        raise ValueError("The original job has no recorded execution or scientific verification failure to repair.")
    destination = folder / "job-repair"
    if destination.exists():
        raise ValueError("The single repair already exists. Review and approve its exact job before execution.")
    design = _read(folder / "design.json")["design"]
    corrected = draft_repair(first / "compute.py", design, failure, folder / "repair-trace.json",
                             csv_contract=binding.get("csv_schema"), handoff=_saved_handoff(folder, binding))
    destination.mkdir()
    for name in [manifest["script"], *manifest["inputs"], "profile.json"]:
        if name != "compute.py":
            shutil.copyfile(first / name, destination / name)
    (destination / "compute.py").write_text(corrected, encoding="utf-8", newline="\n")
    manifest["plan_id"] += "-repair"
    request = _read(destination / "request.json")
    request["measurement_id"] = manifest["plan_id"]
    save_role_record(destination / "request.json", request)
    save_role_record(destination / "job.json", manifest)
    print(json.dumps({"status": "awaiting_repair_approval", "job": str(destination / "job.json"),
                      "plan_id": manifest["plan_id"]}, indent=2))
    return 0


def draft_repair(script, design, failure, trace_path, *, csv_contract=None, handoff=None):
    payloads = {"previous.py": script.read_text(encoding="utf-8"), "reviewed-design.json": json.dumps(design),
                "verification-failure.json": json.dumps(failure),
                "repair-directions.txt": "Repair the job failure. Preserve the measured quantity, "
                "approved cohort, input and output contracts, and reviewed design. Generalize to any valid data. "
                "Return one complete portable script. Use no network, subprocess, or other files."}
    if csv_contract is not None:
        payloads["csv-schema.json"] = json.dumps(csv_contract)
    if handoff is not None:
        payloads[analysis_contract.MANIFEST] = json.dumps(handoff, ensure_ascii=False)
        payloads[analysis_contract.SOURCE] = script.with_name(analysis_contract.SOURCE).read_bytes().decode("utf-8")
    sources = [{"path": name, "content": content, "sha256": hashlib.sha256(content.encode()).hexdigest()}
               for name, content in payloads.items()]
    trace = {}
    try:
        corrected = invoke_role("measurement_integrator", {"sources": sources}, trace)["script"]
        compile(corrected, "compute.py", "exec")
    finally:
        save_role_record(trace_path, trace)
    return corrected


def _review_source(path: Path, evidence_id: str, expected_hash: str) -> dict:
    """Bind read-only source text for inspection to the exact staged script."""
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_hash:
        raise ValueError("The staged analysis script changed during collection.")
    return {"evidence_id": evidence_id, "sha256": expected_hash, "source": data.decode("utf-8-sig")}


def _finish_result(snapshot, record, decision, folder, result, identifier, checks, verification=None, handoff=None,
                   *, script=None):
    if result.stat().st_size > 65536:
        raise ValueError("The follow-up result exceeds the analysis evidence limit.")
    output = _read(result)
    if output.get("execution_failure", {}).get("status") == "failed":
        print(json.dumps({"status": "execution_failed", "result": str(result),
                          "diagnostic": output["execution_failure"]}, indent=2))
        return 2
    if verification is not None:
        verification_result = output.get("scientific_verification", {})
        if (verification_result.get("status") != "passed"
                or verification_result.get("cases") != [{"id": case["id"], "issues": []}
                                                        for case in verification["suite"]["cases"]]):
            print(json.dumps({"status": "scientific_verification_failed", "result": str(result)}, indent=2))
            return 2
    observations = output.get("observations")
    if (output.get("schema_version") != 1 or output.get("measurement_id") != identifier
            or not isinstance(observations, dict) or not observations
            or any(not baseline_checks.is_number(value) for value in observations.values())):
        raise ValueError("The follow-up result does not satisfy the numeric measurement contract.")
    check_result = None
    if checks is not None:
        check_result = baseline_checks.compare_checks(checks, output.get("baseline_observations"))
        save_role_record(result.with_name("baseline-checks.json"), check_result)
        if check_result["status"] != "passed":
            print(json.dumps({"status": "baseline_check_failed",
                              "checks": str(result.with_name("baseline-checks.json"))}, indent=2))
            return 2
    evidence_path = folder / "final-evidence.json"
    payload = snapshot.model_dump(mode="json")
    payload.update(source="replay", remaining_measurements=0, actions=[])

    payload["context"]["follow_up"] = {
        "previous_analysis": proposals.follow_up_context(record), "decision": decision,
        "instruction": "Assess the original question using the cited prior measurements and the follow-up result. "
                       "Explain which conclusions changed or remain unresolved. The follow-up reused the same data "
                       "and supplies zero independent new observations. The compute budget is exhausted.",
    }
    if script is not None:
        payload["context"]["follow_up"]["analysis_script"] = script
    if handoff is not None:
        payload["context"]["follow_up"]["analysis_contract"] = handoff
    if any(item["id"] == identifier for item in payload["evidence"]):
        raise ValueError("The follow-up result ID collides with the original evidence.")
    payload["evidence"].append({"id": identifier, "kind": "measurement",
                                "details": {"result": output, "reviewed_design": _read(folder / "design.json")["design"]}})
    if check_result is not None:
        payload["evidence"][-1]["details"]["baseline_checks"] = check_result
    save_role_record(evidence_path, payload)
    evidence = proposals.read_replay(evidence_path)
    digest = proposals._digest(evidence)
    for path in sorted((folder / "final").glob("*/proposal.json")):
        final = _read(path)
        if final["snapshot_sha256"] == digest and final["status"] == "ready_for_review":
            break
    else:
        path, final = proposals.propose(lambda: evidence, folder / "final")
    summary = {"status": final["status"], "record": str(path)}
    review = final.get("analysis_review", {})
    if final["status"] == "ready_for_review" and review.get("verdict") == "accept":
        # A retry reuses the approved record, including after a tracking outage.
        for root in folder.resolve().parents:
            if (root / "research-factory.toml").is_file():
                run_id = publish_reviewed_result(root, identifier, result, result.with_name("_receipt.json"), review)
                if run_id:
                    summary["mlflow_run_id"] = run_id
                break
    print(json.dumps(summary, indent=2))
    return 0 if final["status"] == "ready_for_review" else 2


def add_parser(commands):
    parser = commands.add_parser("follow-up", help="Execute one reviewed retrospective follow-up on Locust.")
    actions = parser.add_subparsers(dest="follow_up_action", required=True)
    for name in ("prepare", "finish", "repair"):
        action = actions.add_parser(name)
        action.add_argument("--proposal", type=Path, required=True)
        action.add_argument("--output-dir", type=Path, required=True)
        action.set_defaults(handler=command)
        if name == "prepare":
            action.add_argument("--data", type=Path, required=True)
            action.add_argument("--description", required=True)
            action.add_argument("--ssh-profile", type=Path, required=True)
            action.add_argument("--reference-code", type=Path,
                                help="Previously reviewed Python source to preserve the baseline estimator.")
            action.add_argument("--baseline-checks", type=Path,
                                help="JSON list of baseline metrics and numeric tolerances declared before execution.")
            action.add_argument("--scientific-checks", type=Path,
                                help="Reviewer-approved scientific fixture suite JSON and its adjacent input files.")
            action.add_argument("--reviewed-design", type=Path,
                                help="Use the saved approved design that the scientific checks were drafted from.")
            action.add_argument("--csv-schema", type=Path,
                                help="Optional JSON metadata for the exact CSV headers, types, and units.")
            action.add_argument("--analysis-contract", type=Path,
                                help="Frozen baseline bundle from follow-up freeze-baseline.")
    freeze = actions.add_parser("freeze-baseline", help="Bind a reviewed analysis to an approved Locust result.")
    freeze.add_argument("--job", type=Path, required=True, help="Original approved job.json.")
    freeze.add_argument("--design", type=Path, required=True)
    freeze.add_argument("--spec", type=Path, required=True, help="Scope, permitted change, and metric keys.")
    freeze.add_argument("--output-dir", type=Path, required=True)
    freeze.set_defaults(handler=command)


def command(args):
    if args.follow_up_action == "freeze-baseline":
        analysis_contract.freeze(args.job.resolve(), args.design.resolve(), args.spec.resolve(), args.output_dir.resolve())
        return 0
    proposal, folder = args.proposal.resolve(), args.output_dir.resolve()
    if args.follow_up_action == "prepare":
        return prepare(proposal, args.data.resolve(), args.description, args.ssh_profile.resolve(), folder,
                       reference_code=args.reference_code.resolve() if args.reference_code else None,
                       checks=_read(args.baseline_checks) if args.baseline_checks else None,
                       verification_path=args.scientific_checks.resolve() if args.scientific_checks else None,
                       reviewed_design=args.reviewed_design.resolve() if args.reviewed_design else None,
                       continuity_path=args.analysis_contract.resolve() if args.analysis_contract else None,
                       csv_metadata=args.csv_schema.resolve() if args.csv_schema else None)
    if args.follow_up_action == "repair":
        return repair(proposal, folder)
    return finish(proposal, folder)
