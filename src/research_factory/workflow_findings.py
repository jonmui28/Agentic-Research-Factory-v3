"""Bind accepted findings to the workflow receipts, without interpreting arbitrary prose."""
import math
import re

from .research_project import digest


# Acceptance records an attestation. Narrative objections belong in revision records.
_ATTESTATION = re.compile(
    r"(?:checked|verified|evidence checked|checked (?:source version|verified extractions|evidence|inputs)|"
    r"(?:reference|independent) check passed|(?:certified value|synthetic case) verified|"
    r"check against hand calculation)\.?", re.IGNORECASE | re.ASCII
)


def check_acceptance(note, findings, submitted):
    if not _ATTESTATION.fullmatch(note.strip()):
        raise ValueError("Use 'Checked' to attest the computed findings. Use revise or reject for commentary.")
    if submitted is not None and digest(submitted) != digest(findings):
        raise ValueError("Submitted findings differ from the verified results. Check fields, direction, units and windows.")


def derive(results):
    """Only emit assertions about values present in the verified artifact."""
    findings = []
    for mode, result in results.items():
        binding = {"mode": mode, "artifact_digest": digest(result)}
        if result.get("status") == "blocked":
            continue
        if mode == "observational":
            before, after = result["windows"]
            for label, item in result["decisions"].items():
                if item["status"] != "estimated":
                    continue
                value = item["difference"]
                low, high = item["ci95"]
                direction = "increase" if low > 0 else "decrease" if high < 0 else "unresolved"
                if (not all(math.isfinite(v) for v in (low, value, high)) or not low <= value <= high
                        or direction != item["direction"]):
                    raise ValueError("Inconsistent paired difference, interval or direction.")
                findings.append(dict(**binding, field=["decisions", label, "difference"],
                                     value=value, direction=direction, unit=result["unit"],
                                     before=before, after=after, ci95=item["ci95"]))
        elif mode == "estimation":
            first, second = result["groups"]
            delta = result["difference"]
            findings.append(dict(**binding, field=["difference", "point"], value=delta["point"],
                                 unit=result["estimand"], first=first, second=second,
                                 bounds=[delta["low"], delta["high"]]))
        elif mode == "replication" and "recomputed" in result:
            findings.append(dict(**binding, field=["recomputed"], value=result["recomputed"],
                                 reference=result["reference"], tolerance=result["tolerance"]))
        elif mode == "simulation":
            for index, case in enumerate(result["scenarios"]):
                findings.append(dict(**binding, field=["scenarios", index, "power"],
                                     value=case["power"], effect=case["effect"], unit="probability"))
        for check in result.get("numeric_checks", []):
            if check["status"] == "verified":
                findings.append(dict(**binding, field=check["field"], value=check["computed"],
                                     tolerance=check["tolerance"]))
    return findings
