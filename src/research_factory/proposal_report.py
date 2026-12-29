"""Readable Markdown companion to a saved experiment proposal."""

from __future__ import annotations

import json
from pathlib import Path

from .role_contracts import Evidence


def proposal_sections(record: dict, evidence: Evidence, *, in_experiment: bool = False) -> list[str]:
    lines: list[str] = []
    iterations = record.get("iterations", [])
    followup_heading = "###" if in_experiment else "##"
    followup_detail = "####" if in_experiment else "###"

    def section(heading: str, items: list[str]) -> None:
        if items:
            lines.extend(["", heading, "", *(f"- {item}" for item in items)])

    def citations(ids: list[str]) -> str:
        return " (" + ", ".join(f"`{item}`" for item in ids) + ")" if ids else ""

    if record.get("error"):
        lines.extend(["", "## Validation result", "", record["error"]])
    section("## Checked calculations", [
        f"`{calc['id']}`: **{calc['value']}** {calc['unit']}" + citations(calc["evidence_ids"])
        for calc in record.get("checked_calculations", [])
    ])
    if scope := record.get("repair_assessment", {}).get("repair"):
        lines.extend(["", "## Unresolved analysis — repair scope only", "",
                      "The revised analysis is withheld. No measurement or scientific conclusion is approved.",
                      "", f"**Withheld claim:** {scope['withheld_claim']}",
                      "", f"**Independent check:** {scope['independent_check']}"])
    elif analysis := record.get("analysis"):
        lines.extend(["", "## Results analysis"])
        if sufficiency := analysis.get("evidence_sufficiency"):
            lines.extend(["", f"Evidence sufficiency `{sufficiency}`"])
        section("### Findings", [
            f"**{finding.get('claim_type', 'finding').capitalize()}** — {finding['claim']}"
            + citations(finding["evidence_ids"]) for finding in analysis["findings"]
        ])
        if "condition_checks" in analysis:
            section("### Conditions", [
                f"**{check['status']}** {check['condition']} — {check['evidence']}"
                + citations(check["evidence_ids"]) for check in analysis["condition_checks"]
            ])
            for key, title in (("fit_decision", "Fit decision"),
                               ("scientific_conclusion", "Scientific conclusion")):
                finding = analysis[key]
                text = finding["claim"] + citations(finding["evidence_ids"]) if finding else "Not applicable"
                section("### " + title, [text])
        section("### Uncertainties", analysis["uncertainties"])
        section("### Competing explanations", analysis["competing_explanations"])

    if reviews := record.get("analysis_reviews"):
        final_review = reviews[-1]
        lines.extend(["", "## Independent analysis review", "",
                      f"Reviewer verdict `{final_review['verdict']}` after {len(reviews)} review pass(es)."])
        section("### Review issues", [
            f"{issue['severity'].capitalize()} · {issue['explanation']}" + citations(issue["evidence_ids"])
            for review in reviews for issue in review["issues"]
        ])
        section("### Requested analysis changes", [
            change for review in reviews for change in review["requested_changes"]
        ])
        section("### Open analysis questions", [
            question for review in reviews for question in review["unresolved_questions"]
        ])

    if decision := record.get("decision"):
        title = "## Next steps" if in_experiment else "## Next-step proposal"
        status = f" · Status `{record['status']}`" if in_experiment else ""
        lines.extend(["", title, "", f"Decision `{decision['action']}`{status}"])
        selected = next((item for item in evidence.actions if item.id == decision["candidate_id"]), None)
        if selected:
            lines.extend(["", f"**{selected.description}**", "", f"Candidate measurement cost **{selected.measurement_cost}**."])
        if method := decision.get("method_proposal"):
            lines.extend(["", method["description"], "", f"Proposed new measurements **{method['measurement_cost']}**."])
        if decision.get("question"):
            lines.extend(["", f"**Question for the researcher**", "", decision["question"]])
        lines.extend(["", decision["rationale"] + citations(decision["evidence_ids"])])
        section("### Expected outcomes", decision["expected_outcomes"])

    if iterations:
        latest = iterations[-1]
        if design := latest.get("design"):
            lines.extend([
                "", f"{followup_heading} {'Follow-up design' if in_experiment else 'Experimental design'}", "",
                f"- Methods {', '.join(design['methods'])}",
                f"- New measurement budget **{design['measurement_budget']}**",
                f"- Primary metric {design['primary_metric']}",
                f"- Stopping rule {design['stopping_rule']}",
            ])
            section(f"{followup_detail} Controls", design["controls"])
        if review := latest.get("review"):
            lines.extend(["", f"{followup_heading} Design review", "", f"Reviewer verdict `{review['verdict']}`"])
            section(f"{followup_detail} Findings", review["findings"])
            section(f"{followup_detail} Requested changes", review["requested_changes"])
            section(f"{followup_detail} Open questions", review["unresolved_questions"])
        if len(iterations) > 1:
            section(f"{followup_heading} Planning history", [
                f"Pass {entry['number']} · `{entry['status']}`"
                + (f" · `{entry['decision']['candidate_id']}`" if entry["decision"]["candidate_id"] else "")
                for entry in iterations
            ])

    if not record["execution_authorized"]:
        lines.extend(["", "A future experiment requires separate approval."])
    return lines


def write_markdown(output: Path, lines: list[str]) -> Path:
    temporary = output.with_suffix(".md.tmp")
    temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    temporary.replace(output)
    return output


def render_proposal_report(record_path: Path) -> Path:
    record = json.loads(record_path.read_text(encoding="utf-8"))
    evidence = Evidence.model_validate_json(record_path.with_name("evidence.json").read_text(encoding="utf-8"))
    lines = [
        "# Experiment proposal",
        "",
        evidence.question,
        "",
        f"- Status `{record['status']}`",
        f"- Execution authorized **{'yes' if record['execution_authorized'] else 'no'}**",
        f"- Measurement budget considered **{evidence.remaining_measurements}**",
    ]
    if evidence.context.get("charter_id"):
        lines.append(f"- Source campaign `{evidence.context['charter_id']}`")
    if "max_iterations" in record:
        lines.append(f"- Planning passes **{len(record.get('iterations', []))} of {record['max_iterations']}**")
    links = "[Proposal record](proposal.json) · [Evidence snapshot](evidence.json)"
    if record.get("checked_calculations"):
        links += " · [Calculation recipes and results](calculations.json)"
    lines.extend(["", links])
    lines.extend(proposal_sections(record, evidence))
    return write_markdown(record_path.with_suffix(".md"), lines)
