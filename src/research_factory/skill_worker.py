"""Fixed interpreter for generated numerical programs. Run with -I -S -B on JSON stdin."""
import json
from fractions import Fraction
from math import comb
import sys


def endpoints(row, count):
    N, n, x = row["population"], row["sample"], row["positive"]
    # Exact inversion for a simultaneous 95% interval across all strata.
    denominator = comb(N, n)

    def lower(successes):
        left, right = successes, N-n+successes
        while left < right:
            mid = (left+right)//2
            tail = sum(comb(mid, j)*comb(N-mid, n-j) for j in range(successes, n+1))
            if tail * (40*count) >= denominator:
                right = mid
            else:
                left = mid+1
        return left

    return lower(x), N-lower(n-x)


def calculate(code, columns):
    """Evaluate bounded postfix arithmetic with scalar broadcast and a sum reduction."""
    stack = []
    for op in code:
        if op in columns:
            stack.append(columns[op])
        elif op == "sum":
            stack.append([sum(stack.pop(), Fraction())])
        else:
            b, a = stack.pop(), stack.pop()
            if len(a) == 1:
                a = a * len(b)
            if len(b) == 1:
                b = b * len(a)
            if op == "mul":
                stack.append([x*y for x, y in zip(a, b, strict=True)])
            elif op == "div":
                stack.append([x/y for x, y in zip(a, b, strict=True)])
            else:
                raise ValueError("Unknown operation")
    if len(stack) != 1 or len(stack[0]) != 1:
        raise ValueError("Expected a scalar.")
    return str(stack[0][0])


def evaluate(program, groups):
    count = sum(map(len, groups))
    output = []
    for group in groups:
        bounds = [endpoints(row, count) for row in group]
        columns = {name: [Fraction(row[name]) for row in group] for name in ("population", "sample", "positive")}
        columns["lower"] = [Fraction(lo) for lo, _ in bounds]
        columns["upper"] = [Fraction(hi) for _, hi in bounds]
        output.append({name: calculate(code, columns) for name, code in program.items()})
    return output


if __name__ == "__main__":
    payload = json.load(sys.stdin)
    try:
        print(json.dumps([evaluate(payload["program"], case) for case in payload["cases"]]))
    except (ArithmeticError, ValueError, IndexError, KeyError):
        sys.exit(2)
