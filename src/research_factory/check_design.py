"""Draft scientific fixtures and corroborate their answers independently."""

import csv
import json
from pathlib import Path

from .approval import sha256_file
from .model_roles import invoke_role, save_role_record
from .role_contracts import ScientificCalculationOutput, ScientificCheckDraft, ScientificCheckInput
from .scientific_verification import METRIC_TOLERANCES, MetricVerificationSuite
from .scientific_verification_worker import matches


def observations(items):
    mapped = {item.key: item.value for item in items}
    if len(mapped) != len(items):
        raise ValueError("Use each numeric output key once.")
    return mapped


def draft_suite(design_path, description, columns, folder, *, metric_tolerances=None):
    tolerances = METRIC_TOLERANCES.validate_python(metric_tolerances or {}, strict=True)
    digest = sha256_file(design_path)
    design = json.loads(design_path.read_bytes())
    if design.get("status") != "ready_for_review" or design.get("review", {}).get("verdict") != "ready":
        raise ValueError("Use a reviewed design with a ready verdict.")
    if len(set(columns)) != len(columns) or any(not column or "\n" in column or "\r" in column for column in columns):
        raise ValueError("Use unique nonempty CSV column names.")
    brief = ScientificCheckInput.model_validate({"design": design["design"], "review_findings": design["review"]["findings"],
                                                "columns": columns, "data_description": description}).model_dump(mode="json")
    folder.mkdir(parents=True, exist_ok=False)
    traces = {}

    def run(role, payload):
        trace = traces.setdefault(role, {})
        try:
            return invoke_role(role, payload, trace)
        finally:
            save_role_record(folder / "role-traces.json", traces)

    draft = ScientificCheckDraft.model_validate(run("scientific_check_reviewer", brief))
    checks = draft.checks
    if len({check.id.casefold() for check in checks}) != len(checks):
        raise ValueError("The reviewer returned duplicate fixture IDs.")
    if any(len(row) != len(columns) for check in checks for row in check.rows):
        raise ValueError("The reviewer returned fixture rows with the wrong number of columns.")
    expected = {check.id: observations(check.expected) for check in checks}
    results = {}
    if checks:
        fixtures = [{"id": check.id, "rows": check.rows} for check in checks]
        reply = ScientificCalculationOutput.model_validate(run("scientific_check_calculator", {**brief, "fixtures": fixtures}))
        results = {row.id: row for row in reply.results}
        if len(results) != len(reply.results) or results.keys() != expected.keys():
            raise ValueError("The calculator must return one independent result per fixture.")
    verified, audit = [], []
    for check in checks:
        independent = results[check.id]
        actual = observations(independent.observations)
        required = expected[check.id]
        missing = set(check.absent)
        fixture_tolerances = {key: tolerances[key] for key in required if key in tolerances}
        disagreements = [key for key, value in required.items()
                         if not matches(actual.get(key), value, fixture_tolerances.get(key, 0))]
        disagreements.extend(sorted((missing - set(independent.absent)) | (missing & (actual.keys() | required.keys()))))
        audit.append({"id": check.id, "purpose": check.purpose, "disagreements": disagreements,
                      "calculation": independent.reasoning})
        if not disagreements:
            verified.append({"id": check.id, "data": f"fixture-{check.id}.csv", "expected": required,
                             "absent": check.absent, "tolerances": fixture_tolerances})
    if sha256_file(design_path) != digest:
        raise ValueError("The reviewed design changed during check drafting.")
    audit_path = folder / "check-design.json"
    suite_path = folder / "suite.json"
    fixture_hashes = {}
    if verified:
        suite = MetricVerificationSuite.model_validate({"schema_version": 2, "cases": verified})
        confirmed = {check.id: check.data for check in suite.cases}
        for check in checks:
            if check.id in confirmed:
                with (folder / confirmed[check.id]).open("x", encoding="utf-8", newline="") as file:
                    writer = csv.writer(file, lineterminator="\n")
                    writer.writerow(columns)
                    writer.writerows(check.rows)
                fixture_hashes[confirmed[check.id]] = sha256_file(folder / confirmed[check.id])
        save_role_record(suite_path, suite.model_dump(mode="json"))
    save_role_record(audit_path, {"design_sha256": digest, "checks": audit, "limitations": draft.limitations,
                                 "suite_sha256": sha256_file(suite_path) if verified else None,
                                 "fixture_sha256": fixture_hashes, "metric_tolerances": tolerances})
    return suite_path if verified else None


def command(args):
    tolerances = json.loads(args.metric_tolerances.read_bytes()) if args.metric_tolerances else None
    path = draft_suite(args.design, args.description, args.column, args.output_dir, metric_tolerances=tolerances)
    print(json.dumps({"status": "ready_for_review" if path else "no_corroborated_checks",
                      "suite": str(path) if path else None}, indent=2))
    return 0 if path else 2


def add_parser(commands):
    parser = commands.add_parser("draft-scientific-checks",
                                 help="Draft CSV checks from a reviewed plan and independently calculate their answers.")
    parser.add_argument("--design", type=Path, required=True)
    parser.add_argument("--description", required=True)
    parser.add_argument("--column", action="append", required=True, help="Repeat in CSV column order.")
    parser.add_argument("--metric-tolerances", type=Path,
                        help="Reviewed JSON map of continuous output keys to absolute tolerances. Other keys are exact.")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.set_defaults(handler=command)
