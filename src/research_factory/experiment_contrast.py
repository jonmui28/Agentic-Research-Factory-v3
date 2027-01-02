"""Shared experiment-design instructions. The study owns metrics and selection."""

CONTRAST_PROTOCOL = (
    "Before choosing the next experiment, identify two distinct plausible explanations "
    "for a specific observation. Cite the measurement and its relevant control. Explain "
    "what each could account for and what the evidence cannot distinguish yet. "
    "State the primary explanation in your diagnosis or evidence and the rival in "
    "competing_explanation. Choose a comparison that distinguishes them. Name the "
    "reference step, change one factor and state what stays fixed. If the available "
    "actions confound factors, identify the limitation. In your forecast or prediction, "
    "give A and B separate, non-overlapping expectations for the SAME measurable "
    "quantity, with units, direction or thresholds, and a result that leaves both "
    "unresolved. Specify what would refute A. Use only measurements the protocol "
    "returns. When no available measurement separates the explanations, say why, name "
    "the missing measurement and label the next fit exploratory. Do not infer a cause "
    "from a score reversal alone. On the next observation compare both forecasts with "
    "the result using the original criteria. Keep an inconclusive result unresolved. "
    "Rank models by the study's existing rule independently of the explanation."
)


def experiment_protocol(protocol: str, *, measured: bool, remaining: int) -> str:
    """Apply the same design standard to open-ended and catalog-based follow-ups."""
    if not remaining:
        return protocol + (
            "\nReview the last comparison against both original predictions if present. "
            "State which explanations remain viable. Do not propose another experiment."
        )
    if not measured:
        return protocol
    return f"{protocol}\n{CONTRAST_PROTOCOL}"
