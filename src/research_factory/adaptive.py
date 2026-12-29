"""Fixed-budget adaptation over a study-defined catalog and development metrics."""

from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite

from .model_roles import invoke_role, locked_agents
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

    def run(self, measure: Callable, decide: Callable = invoke_role) -> dict:
        """Measure one registered design per round. Return a choice before external grading."""
        with locked_agents():
            return self._run(measure, decide)

    def _run(self, measure: Callable, decide: Callable) -> dict:
        calls = []
        if not 1 <= self.rounds <= len(self.candidates):
            raise ValueError("Insufficient designs for the requested budget")
        if len(set(self.candidates)) != len(self.candidates) or self.baseline in self.candidates:
            raise ValueError("Design identifiers must be unique")
        if "stop" in (*self.candidates, self.baseline):
            raise ValueError("Reserved action identifier")
        history = []
        remaining = list(self.candidates)
        current = self.baseline
        proposal = None
        metrics = None
        for step in range(self.rounds + 1):
            observed = dict(measure(step, current))
            if not observed or not all(type(v) in (float, int) and isfinite(v) for v in observed.values()):
                raise ValueError("Expected finite development metrics")
            if metrics is None:
                metrics = set(observed)
            if metrics != set(observed):
                raise ValueError("Inconsistent development metrics")
            score = self.rank(observed.copy())
            if not isfinite(score):
                raise ValueError("Invalid selection score")
            if not history or score > best:
                incumbent, best = current, score
            history.append(dict(step=step, design=current, proposal=proposal,
                                validation=observed, score=score, incumbent=incumbent))
            review_measurement(history)
            packet = AdaptiveRequest(goal=self.goal, protocol=self.protocol,
                                     history=history, incumbent=incumbent,
                                     remaining=self.rounds - step,
                                     available=remaining if step < self.rounds else [])
            trace = {"historical": True}
            answer = decide("adaptive_planner", packet.model_dump(mode="json"), trace)
            if "agent_lock_sha256" in trace:
                calls.append({key: trace[key] for key in (
                    "agent_lock_sha256", "role_sha256", "input_sha256", "prompt_sha256", "output_sha256"
                )})
            proposal = record_decision(answer, history)
            current = proposal["choice"]
            if step == self.rounds:
                if current != "stop":
                    raise ValueError("Budget exhausted")
                result = dict(history=history, selected=incumbent, review=proposal)
                if calls:
                    result["agent_calls"] = calls
                return result
            if current not in remaining:
                raise ValueError("Unknown or previously measured design")
            remaining.remove(current)
        raise RuntimeError("Missing review")
