"""Map reviewed publications to the maturity and injury pilot comparisons."""

import argparse
import csv
import json
from pathlib import Path


QUESTIONS = {
    "interval_vs_before": "All injuries between PHV and menarche versus before PHV",
    "interval_vs_after": "All injuries between PHV and menarche versus after menarche",
    "bone_phv": "Bone injury near PHV versus reference time",
    "tendon_phv": "Tendon injury near PHV versus reference time",
    "ligament_menarche": "Ligament injury near menarche versus reference time",
    "tissue_difference": "Direct comparison of timing effects across tissues",
}
FIELDS = ("report_id", "cohort_id", "comparison", "directness", "status", "locator", "reason")


def evidence_map(path: Path) -> dict:
    """Count verified reports and cohorts separately for each contrast."""
    groups = {key: {"direct": [], "indirect": []} for key in QUESTIONS}
    pending = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if sorted(reader.fieldnames or []) != sorted(FIELDS):
            raise ValueError(f"Expected CSV columns: {', '.join(FIELDS)}")
        try:
            for row in reader:
                if None in row or not all(value and value.strip() for value in row.values()):
                    raise ValueError(f"Line {reader.line_num}: check missing or extra fields.")
                record = {key: value.strip() for key, value in row.items()}
                comparison = record["comparison"]
                if comparison not in groups:
                    raise ValueError(f"Line {reader.line_num}: unknown comparison {comparison!r}.")
                level = record["directness"]
                if level not in groups[comparison]:
                    raise ValueError(f"Line {reader.line_num}: expected direct or indirect.")
                if record["status"] == "pending":
                    pending.append(record)
                elif record["status"] == "verified":
                    groups[comparison][level].append(record)
                else:
                    raise ValueError(f"Line {reader.line_num}: expected pending or verified.")
        except csv.Error as error:
            raise ValueError(f"Line {reader.line_num}: {error}") from error

    comparisons = {}
    for key, levels in groups.items():
        records = levels["direct"] + levels["indirect"]
        comparisons[key] = {
            "question": QUESTIONS[key],
            "reports": len({row["report_id"] for row in records}),
            "cohorts": len({row["cohort_id"] for row in records}),
            "direct_cohorts": len({row["cohort_id"] for row in levels["direct"]}),
            "indirect_only_cohorts": len(
                {row["cohort_id"] for row in levels["indirect"]}
                - {row["cohort_id"] for row in levels["direct"]}
            ),
            "sources": records,
        }
    return {"comparisons": comparisons, "pending": pending}


def command(args: argparse.Namespace) -> int:
    print(json.dumps(evidence_map(args.register), indent=2))
    return 0


def add_parser(commands):
    parser = commands.add_parser("maturity-map", help="Map reviewed injury evidence by maturity comparison.")
    parser.add_argument("register", type=Path, help="CSV of report-level evidence decisions.")
    parser.set_defaults(handler=command)
