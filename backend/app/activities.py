"""Verified, coefficient-derived activities. Answers stay on the server."""

import random
import re
from fractions import Fraction
from sympy import Poly, Symbol, expand
from .safe_parser import parse


def fmt(expr):
    return str(expr).replace("**", "^").replace("*", "·")


def choices(correct, distractors):
    items = list(dict.fromkeys([expand(correct), *(expand(d) for d in distractors)]))
    random.SystemRandom().shuffle(items)
    return [fmt(i) for i in items], fmt(expand(correct))


def build(previous, attempt):
    old, new = parse(previous), parse(attempt)
    x = Symbol(old.variable or new.variable or "x", real=True)
    changed = [i for i, (p, q) in enumerate(zip(old.sides, new.sides)) if p != q]
    if len(changed) != 1:
        return None
    i = changed[0]
    p, q = old.sides[i], new.sides[i]
    poly = Poly(p, x)
    family = None
    original_side = previous.split("=")[i].strip()
    compact = "".join(original_side.split()).replace("−", "-").replace("×", "*")
    variable_term = r"(?:[0-9]+\*?)?[a-zA-Z]"
    binomial = rf"\((?:[+-]?{variable_term}[+-][0-9]+|[+-]?[0-9]+[+-]{variable_term})\)"
    squared = re.fullmatch(rf"({binomial})(?:\^2|²|\*\*2)", compact)
    if poly.degree() == 2 and squared:
        inner = Poly(parse(squared[1]).sides[0], x)
        a, b = inner.nth(1), inner.nth(0)
        if a and b and expand(p - q) == 2 * a * b * x:
            family = "square"
    elif poly.degree() == 1 and re.fullmatch(r"-[0-9]+\*?" + binomial, compact):
        a, b = poly.nth(1), poly.nth(0)
        if a and b and q in (a * x - b, -a * x + b):
            family = "sign"
    if not family:
        return None
    distractor = p - a * b * x if family == "square" else -p
    options, answer = choices(p, [q, distractor])
    return dict(
        kind=family,
        x=x,
        a=a,
        b=b,
        original=p,
        written=q,
        options=options,
        answer=answer,
        previous=previous,
        attempt=attempt,
        side=i,
    )


def transfer(task, number):
    x = task["x"]
    b = abs(task["b"]) + number
    if task["kind"] == "square":
        term = abs(task["a"]) * x
        prompt = f"({fmt(term)} + {b})²"
        p = (term + b) ** 2
        wrong = [term**2 + b**2, term**2 + term * b + b**2]
    else:
        k = number + 2
        prompt = f"−{k}({x} − {b})"
        p = -k * (x - b)
        wrong = [-k * x - k * b, -k * x + b]
    return (prompt, *choices(p, wrong))


def completion(question):
    line = parse(question)
    if len(line.sides) != 2 or not line.variable:
        return None
    x = Symbol(line.variable, real=True)
    p = Poly(line.sides[0] - line.sides[1], x)
    if p.degree() not in (1, 2):
        return None
    roots = p.real_roots()
    if not roots or not all(r.is_Rational for r in roots):
        return None
    options, answer = choices(p.as_expr(), [p.as_expr() + 1, p.as_expr() - 1])
    return options, answer, {Fraction(int(r.p), int(r.q)) for r in roots}


def root_entry(text):
    parts = text.split(",")
    if not all(
        re.fullmatch(r"[+-]?\d{1,12}(?:/[1-9]\d{0,11})?", t.strip()) for t in parts
    ):
        return set()
    return {Fraction(t.strip()) for t in parts}
