"""Independent reference calculations and challenge cases. No candidate code is imported."""
from math import fsum, isclose

from scipy.stats import hypergeom


def reference(groups, scale):
    tails = .05 / (2 * sum(map(len, groups)))
    result = []
    for rows in groups:
        totals = [0, 0]
        terms = []
        for row in rows:
            N, n, x = row["population"], row["sample"], row["positive"]
            terms.append(N * (x / n))
            # Independent implementation. Invert the two scipy tails directly.
            for index in (0, 1):
                a, b = x, N-n+x
                while a < b:
                    mid = (a+b+index)//2
                    prob = (hypergeom.sf(x-1, N, mid, n) if index == 0
                            else hypergeom.cdf(x, N, mid, n))
                    if (prob >= tails or isclose(prob, tails, rel_tol=1e-10)) == (index == 0):
                        b = mid-index
                    else:
                        a = mid+1-index
                totals[index] += a
        divisor = sum(r["population"] for r in rows) if scale == "share" else 1
        result.append(dict(point=fsum(terms)/divisor, low=totals[0]/divisor, high=totals[1]/divisor))
    return result


def suite(scale):
    def group(*rows):
        return [dict(population=N, sample=n, positive=x) for N, n, x in rows]

    cases = {
        "unequal_weights": [group((50, 5, 4), (450, 10, 1)), group((350, 20, 3), (30, 15, 7))],
        "census": [group((8, 8, 0)), group((35, 35, 35))],
        "boundary": [group((200, 15, 15), (98, 9, 0)), group((14, 3, 0))],
        "unequal_samples": [group((82, 4, 1)), group((42, 7, 1), (99, 11, 10), (91, 2, 1))],
        "same_share": [group((100, 10, 5)), group((150, 12, 6))],
    }
    return [{"id": name, "groups": groups, "expected": reference(groups, scale)}
            for name, groups in cases.items()]


def failures(observed, expected):
    return sorted({metric for actual, target in zip(observed, expected, strict=True)
                   for metric in target if not isclose(actual[metric], target[metric], abs_tol=1e-12, rel_tol=1e-12)})


def check_contrast(estimate, status, reference_groups):
    first, second = reference_groups
    differences = [b - a for b in (second["low"], second["high"]) for a in (first["low"], first["high"])]
    expected = dict(low=min(differences), high=max(differences), point=fsum([second["point"], -first["point"]]))
    direction = ("increase" if second["low"] > first["high"] else
                 "decrease" if first["low"] > second["high"] else "inconclusive")
    if failures([estimate], [expected]) or status != direction:
        raise ValueError("Contrast or interpretation failed independent verification.")
