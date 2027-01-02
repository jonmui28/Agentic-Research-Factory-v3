"""Bounded local learning of eligibility checks from labelled examples.

Only categorical equality rules are executable. No source code, prompt, or
model-produced text is evaluated. The researcher supplies independent cases.
"""
from pydantic import Field

from .research_project import digest
from .role_contracts import Contract, ForecastText


class Example(Contract):
    attributes: dict[str, str]
    eligible: bool


class Challenge(Contract):
    purpose: ForecastText
    fields: list[ForecastText] = Field(min_length=1, max_length=20)
    training: list[Example] = Field(min_length=2)
    validation: list[Example] = Field(min_length=2)


def accepts(rule, attributes):
    for field, expected in rule.items():
        value = attributes.get(field)
        if isinstance(expected, list):
            if value not in expected:
                return False
        elif value != expected:
            return False
    return True


def correct(rule, examples):
    return all(accepts(rule, case.attributes) == case.eligible for case in examples)


def learn(challenge, rounds, library):
    for cases in (challenge.training, challenge.validation):
        if {c.eligible for c in cases} != {True, False}:
            raise ValueError("Include positive and negative checks in both sets.")
    if {digest(c.attributes) for c in challenge.training} & {digest(c.attributes) for c in challenge.validation}:
        raise ValueError("Validation rows must be independent of training.")
    for profile in library:
        rule = profile["rule"]
        if (profile["purpose"] == challenge.purpose and set(rule) <= set(challenge.fields)
                and correct(rule, challenge.training) and correct(rule, challenge.validation)):
            return profile, [{"status": "reused"}]
    if all(c.eligible == bool(c.attributes) for c in challenge.training + challenge.validation):
        raise ValueError("Provide counterexamples with attributes.")
    attempts = []
    positives = [c.attributes for c in challenge.training if c.eligible]
    rule = {}
    for field in challenge.fields:
        if len(attempts) == rounds:
            break
        values = {r.get(field) for r in positives}
        # Bound categorical alternatives by the supplied positive cases. Never
        # use the independent checks to choose additional values or fields.
        if None in values or len(values) > 8:
            continue
        rule[field] = values.pop() if len(values) == 1 else sorted(values)
        passed = correct(rule, challenge.training)
        attempts.append({"fields": list(rule), "status": "candidate" if passed else "counterexample"})
        if passed:
            if not correct(rule, challenge.validation):
                attempts[-1]["status"] = "failed independent check"
                break
            version = 2 if any(isinstance(v, list) for v in rule.values()) else 1
            return {"purpose": challenge.purpose, "rule": rule, "version": version}, attempts
    return None, attempts
