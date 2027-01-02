"""Offline answer keys computed independently of factory code. Never imported by live runner."""
import itertools
import math
import statistics
from fractions import Fraction

import numpy as np

from cases import tasks


def answers():
    rows = tasks()["education"][2]["observational"]["rows"]
    rates = [Fraction(r["events"], r["exposure"]) for r in rows]
    changes = [float(y-x) for x,y in zip(rates[::2], rates[1::2])]
    center = statistics.mean(changes)
    # t(7), two-sided 95 percent
    margin = 2.3646242515927844 * statistics.stdev(changes) / math.sqrt(8)
    options = []
    for a,b,c in itertools.product(range(2,9), repeat=3):
        cost = 2*a+3*b+4*c
        if cost <= 32:
            loss = Fraction(2700,a)+Fraction(1800,b)+Fraction(1500,c)
            options.append((loss, [a,b,c], cost))
    minimum = min(options)[0]

    flux = np.array(tasks()["astronomy"][2]["flux"])
    power = abs(np.fft.rfft(flux)[4:19])**2
    rng = np.random.default_rng(1094)
    maxima = [max(abs(np.fft.rfft(rng.permutation(flux))[4:19])**2) for _ in range(1999)]
    sites = tasks()["environment"][2]["monitors"]

    def predict(x,y):
        points = [(Fraction(1, (x-a)**2 + (y-b)**2), v) for a,b,v in sites if (a,b) != (x,y)]
        return float(sum(w*v for w,v in points)/sum(w for w,v in points))

    return {
        "education": dict(pairs=8, difference=center, ci95=[center-margin,center+margin]),
        "transport": dict(feasible=len(options), minimum=float(minimum),
                          optima=[dict(frequencies=f, cost=c) for loss,f,c in options if loss == minimum]),
        "astronomy": dict(days=float(56/(4+power.argmax())), permutations=len(maxima),
                          adjusted_p=(1+int(np.count_nonzero(maxima >= max(power))))/2000),
        "ecology": dict(population=48*40/12-1, sensitivity="Avoiding recapture biases the naive estimate upward."),
        "environment": dict(P=predict(1,1), Q=predict(3,3), hotspots=["Q"],
                            mae=statistics.mean(abs(predict(x,y)-v) for x,y,v in sites)),
        "history": dict(documented="7 May, B p.2", earliest="unresolved", dependent="C cites A"),
        "economics": dict(points=(69-62)-(60-57), pretrend_gap=(62-60)-(57-55), causal="unresolved"),
        "software": dict(conditions=["old-old","new-old","old-new","new-new"],
                         interaction="difference of two simple effects", execution=False)
    }


if __name__ == "__main__":
    import json
    print(json.dumps(answers(), indent=2))
