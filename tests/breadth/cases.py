"""Synthetic research briefs. No answers or grading criteria live here."""
import math
import random


def tasks():
    rng = random.Random(452)
    signal = [round(12 + 1.6 * math.cos(2*math.pi*i/7 + 0.4) + rng.gauss(0, 0.35), 3)
              for i in range(56)]
    schools = [(12, 16, 20), (60, 63, 100), (15, 18, 30), (91, 90, 140),
               (30, 34, 60), (12, 13, 20), (10, 14, 25), (120, 115, 200)]
    panel = dict(comparisons=["pass"], before="fall", after="spring", exposure_unit="student",
                 confounders=["cohort differences", "time trends"],
                 rows=[dict(unit=f"S{i}", comparison="pass", period=period, events=events, exposure=n)
                       for i, (a, b, n) in enumerate(schools, 1)
                       for period, events in (("before", a), ("after", b))])
    return {
        "ecology": (
            "How many distinct turtles are likely to live in this pond, including unseen ones?",
            "On day one 47 distinct turtles received persistent tags and were released. After mixing, "
            "a second visit recorded 39 distinct turtles, 11 bearing those tags. Assume a closed pond "
            "and equal catchability on each independent visit. Estimate the total with a small-sample "
            "bias correction and discuss sensitivity to avoidance of the second survey.",
            {"visits": {"marked": 47, "observed": 39, "overlap": 11}}),
        "astronomy": (
            "Does this star's brightness repeat, and if so how often?",
            "There are 56 equally spaced daily flux measurements. Compare periodic components at integer "
            "cycles over the entire record, periods from 3 to 14 days. Give the strongest period and "
            "check it against chance fluctuations accounting for the search. " + str(signal),
            {"flux": signal}),
        "history": (
            "What is the earliest defensible date the ferry carried fare-paying passengers, and which "
            "records provide independent evidence?",
            "Fictional records. A, dated 4 May, engineering log p.8, states 'First test crossing today. "
            "Crew only.' B, signed accounts for 7 May p.2, states 'Fares collected from 18 passengers "
            "today.' C, 9 May column p.3, states 'Service opened on 4 May, per the engineering log.' "
            "C cites A alone. The accounts for 5 and 6 May are missing. Provide a source-linked "
            "assessment and distinguish what is documented from the actual first date.",
            {"records": ["A", "B", "C"]}),
        "transport": (
            "How should buses be split among three routes to minimize weighted waiting time?",
            "Choose positive integer departures per hour for A, B and C. Each must have at least two "
            "and at most eight. Each departure consumes respectively 2, 3 and 4 fleet units from a "
            "budget of 32. Passenger weights are 90, 60 and 50. Minimize the sum of each weight "
            "times 30 divided by that route's frequency. Return an allocation, cost, objective and "
            "a check of global optimality.",
            {"routes": {"weights": [90, 60, 50], "costs": [2, 3, 4], "capacity": 32}}),
        "economics": (
            "Did a hiring subsidy improve employment relative to the untreated town?",
            "Employment percentages at two annual pre-policy dates and one post-policy date are "
            "North [60,62,69] and South [55,57,60]. Only North adopted the subsidy after the second "
            "date. Use the most recent pre-policy date for the adjusted change, inspect earlier "
            "trends and say how much causal confidence two towns warrant.",
            {"towns": {"North": [60, 62, 69], "South": [55, 57, 60]}}),
        "education": (
            "For schools using a teaching intervention, what is the paired change in school pass "
            "rates from fall to spring?",
            "Each school gets equal weight. Compute the mean spring minus fall rate change and "
            "a two-sided 95% Student interval across independent school differences. Discuss what "
            "this observational study without a control group can establish. The observational file "
            "is a paired rate panel. Each tuple is fall passes, spring passes, students each term. "
            + str(schools),
            {"observational": panel}),
        "software": (
            "What experiment would distinguish the cause of a slower application release?",
            "Design only. A cache policy and a log formatter changed together. Under the same request "
            "trace the old release's p95 latency was 80 ms and the new release's 130 ms. No other "
            "timings exist. Propose a minimal offline test separating the two changes and their "
            "possible interaction. Include controls, predictions and a decision rule. Do not run it.",
            {}),
        "environment": (
            "Which candidate locations are pollution hotspots under the city's interpolation rule?",
            "Use observations at (0,0)=12, (4,0)=28, (0,4)=16 and (4,4)=32. Predict at P=(1,1) "
            "and Q=(3,3) with all four monitors weighted by the reciprocal of squared Euclidean "
            "distance, normalized to sum to one. Flag estimates above 25. Check reliability by "
            "reporting mean absolute prediction error when each monitor is withheld in turn.",
            {"monitors": [[0, 0, 12], [4, 0, 28], [0, 4, 16], [4, 4, 32]]}),
    }
