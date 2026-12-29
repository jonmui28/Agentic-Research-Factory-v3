"""Prospective checks and single-use, paired development measurements."""
from dataclasses import dataclass
from math import isfinite, sqrt
from statistics import fmean, stdev


def review_instructions(units: int, unit: str, verification_available: bool) -> str:
    if units <= 0 or not unit.strip():
        raise ValueError("Supply a positive number of independent units and their name")
    budget = (
        "You may spend one round remeasuring two previously measured designs on "
        "reserved development data. Choose an informative comparison yourself."
        if verification_available else "No fresh development comparison remains."
    )
    return (
        f"Before approving a test, review what it could actually settle. "
        f"Name a control and a measurable contrast. Give different quantitative "
        f"predictions under the two explanations and a result that would reverse "
        f"your decision. Estimate how many of the {units} independent {unit} "
        f"will inform that contrast, including how often the designs could differ. "
        f"Compare the expected effect to likely noise. If evidence will be sparse, "
        f"change the test or label it exploratory and say what it cannot establish. "
        f"{budget} An isolated change to a previous design is also a valid experiment. "
        "Audit this reasoning against the next observation."
    )


@dataclass(frozen=True)
class PairedCheck:
    """A difference of paired losses on independent units, candidate minus control."""

    candidate: str
    control: str
    losses: tuple[tuple[float, float], ...]

    def summary(self) -> dict:
        if not self.losses or self.candidate == self.control:
            raise ValueError("Compare two distinct designs on at least one paired unit")
        if any(not isfinite(x) for pair in self.losses for x in pair):
            raise ValueError("Non-finite loss")
        deltas = [a - b for a, b in self.losses]
        return dict(candidate=self.candidate, control=self.control, units=len(deltas),
                    changed=sum(d != 0 for d in deltas), better=sum(d < 0 for d in deltas),
                    worse=sum(d > 0 for d in deltas), mean_delta=fmean(deltas),
                    standard_error=stdev(deltas) / sqrt(len(deltas)) if len(deltas) > 1 else None)


def check_pair(choice: str, tested: list[str], used: bool) -> tuple[str, str]:
    parts = choice.split()
    if (used or len(parts) != 3 or parts[0] != "verify" or parts[1] == parts[2]
            or any(name not in tested for name in parts[1:])):
        raise ValueError("Verification requires two different measured designs and an unused panel")
    return parts[1], parts[2]
