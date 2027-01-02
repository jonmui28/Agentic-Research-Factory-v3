"""Fixed-budget adaptation over a study-defined catalog and development metrics."""

from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite

from .verification import PairedCheck, check_pair, review_instructions
from .model_roles import invoke_role, locked_agents
from .experiment_contrast import experiment_protocol
from .condition_audit import record_decision, review_measurement
from .role_contracts import AdaptiveRequest


@dataclass(frozen=True)
class AdaptiveStudy:
    goal: str
    protocol: str
    baseline: str
    candidates: tuple[str, ...]
    rounds: int
    rank: Callable[[dict[str, float]], float]


    # The study owns the reserved units, their grouping and measurement procedure.
    # A verification callback returns paired losses in the order it was called.
    confirmation: Callable[[int, str, str], PairedCheck] | None = None
    panel_units: int = 0
    unit_name: str = "groups"

    def run(self, measure: Callable, decide: Callable = invoke_role) -> dict:
        """Freeze a design or a paired recheck before every development measurement."""
        with locked_agents():
            return self._run(measure, decide)

    def _run(self, measure: Callable, decide: Callable) -> dict:
        enabled = self.confirmation is not None
        if not 1 <= self.rounds <= len(self.candidates) + int(enabled) or not self.candidates:
            raise ValueError("Insufficient designs for the requested budget")
        ids = (*self.candidates, self.baseline)
        if len(set(ids)) != len(ids):
            raise ValueError("Design identifiers must be unique")
        if "stop" in ids or (enabled and any(k.split()[:1] == ["verify"] for k in ids)):
            raise ValueError("Reserved action identifier")
        if enabled and (type(self.panel_units) is not int or self.panel_units < 1 or not self.unit_name.strip()):
            raise ValueError("Specify the independent units available for confirmation")

        history = []
        calls = []
        remaining = list(self.candidates)
        tested = {}
        current = self.baseline
        proposal = None
        metrics = None
        verified = False
        for step in range(self.rounds + 1):
            if current in remaining or step == 0:
                if step:
                    remaining.remove(current)
                observed = dict(measure(step, current))
                if not observed or not all(type(v) in (float, int) and isfinite(v)
                                           for v in observed.values()):
                    raise ValueError("Expected finite development metrics")
                if metrics is None:
                    metrics = set(observed)
                if metrics != set(observed):
                    raise ValueError("Inconsistent development metrics")
                score = self.rank(observed.copy())
                if not isfinite(score):
                    raise ValueError("Invalid selection score")
                if not tested or score > best:
                    incumbent, best = current, score
                tested[str(step)] = current
                history.append(dict(step=step, design=current, proposal=proposal,
                                    validation=observed, score=score, incumbent=incumbent))
            else:
                # This panel has a different distribution. Never pool it into screening scores.
                left, right = check_pair(current, list(tested), verified)
                candidate, control = tested[left], tested[right]
                result = self.confirmation(step, candidate, control)
                if (result.candidate, result.control) != (candidate, control):
                    raise ValueError("Unexpected confirmation pair")
                if len(result.losses) != self.panel_units:
                    raise ValueError("Unexpected number of confirmation units")
                history.append(dict(step=step, verification=result.summary(), proposal=proposal,
                                    incumbent=incumbent))
                verified = True

            budget = self.rounds - step
            available = list(remaining) if budget else []
            protocol = self.protocol
            if enabled and budget:
                can_verify = len(tested) >= 2 and not verified
                protocol += "\n" + review_instructions(self.panel_units, self.unit_name, can_verify)
                if can_verify:
                    available.extend(f"verify {a} {b}" for a in tested for b in tested if a != b)
                    protocol += (" Verification names two screening step numbers, candidate then "
                                 "control. Negative paired loss difference favors the candidate. "
                                 "Use the results to interpret the screening ranking, which is fixed.")
            review_measurement(history)
            protocol = experiment_protocol(protocol, measured=bool(history), remaining=budget)
            packet = AdaptiveRequest(goal=self.goal, protocol=protocol,
                                     history=history, incumbent=incumbent,
                                     remaining=budget, available=available)
            trace = {"historical": True}
            answer = decide("adaptive_planner", packet.model_dump(mode="json"), trace)
            if "agent_lock_sha256" in trace:
                calls.append({key: trace[key] for key in (
                    "agent_lock_sha256", "role_sha256", "input_sha256", "prompt_sha256", "output_sha256"
                )})
            proposal = record_decision(answer, history)
            current = proposal["choice"]
            if not budget:
                if current != "stop":
                    raise ValueError("Budget exhausted")
                result = dict(history=history, selected=incumbent, review=proposal)
                if calls:
                    result["agent_calls"] = calls
                return result
            if current not in available:
                raise ValueError("Unknown or previously measured design")
        raise RuntimeError("Missing review")
