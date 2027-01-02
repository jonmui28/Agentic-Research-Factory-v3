"""Fixed numerical stack interpreter. No generated Python or imports."""
import json
import math
import re
import sys


def execute(code, row):
    stack = []
    tokens = code.split()
    if len(tokens) > 80:
        raise ValueError
    for token in tokens:
        if re.fullmatch(r"x[0-9]{1,2}", token):
            value = float(row[int(token[1:])])
        elif re.fullmatch(r"[0-9]{1,12}(?:[.][0-9]{1,12})?", token):
            value = float(token)
        else:
            b, a = stack.pop(), stack.pop()
            if token == "+":
                value = a+b
            elif token == "-":
                value = a-b
            elif token == "*":
                value = a*b
            elif token == "/":
                value = a/b
            else:
                raise ValueError
        if not math.isfinite(value):
            raise ValueError
        stack.append(value)
    result, = stack
    return result


if __name__ == "__main__":
    codes, rows = json.load(sys.stdin)
    print(json.dumps([[execute(c, r) for c in codes] for r in rows], allow_nan=False))
