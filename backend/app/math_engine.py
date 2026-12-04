"""Offline verification of consecutive, ordered main-work lines."""

import argparse
import json
from sympy import Poly, Symbol, degree, expand
from .safe_parser import Line, NORMALIZE, Unsupported, parse


def _norm_text(raw):
    return "".join(raw.translate(NORMALIZE).replace("**", "^").split())


def parse_step(raw):
    """Parse a single equation/expression or bounded multi-root form (± or comma list)."""
    try:
        return parse(raw)
    except Unsupported:
        if "=" not in raw:
            raise
        if "±" in raw and raw.count("=") == 1:
            lhs, rhs = raw.split("=", 1)
            rhs_s = rhs.strip()
            if rhs_s.startswith("±"):
                val = rhs_s[1:].strip()
                a = parse(f"{lhs}=({val})")
                b = parse(f"{lhs}=-({val})")
                var = a.variable or b.variable
                if a.variable and b.variable and a.variable != b.variable:
                    raise Unsupported("multiple variables")
                x = Symbol(var or "x", real=True)
                combined = expand((a.sides[0] - a.sides[1]) * (b.sides[0] - b.sides[1]))
                if degree(combined, x) > 4:
                    raise Unsupported("polynomial degree exceeds four")
                return Line(raw, (combined, parse("0").sides[0]), var)
        if "," in raw:
            parts = [p.strip() for p in raw.split(",") if p.strip()]
            if len(parts) >= 2 and "=" in parts[0]:
                lhs0 = parts[0].split("=", 1)[0]
                parsed = []
                for idx, part in enumerate(parts):
                    item = parse(part if "=" in part or idx == 0 else f"{lhs0}={part}")
                    if len(item.sides) != 2:
                        raise Unsupported("mixed equation list")
                    parsed.append(item)
                vars_ = {p.variable for p in parsed if p.variable}
                if len(vars_) > 1:
                    raise Unsupported("multiple variables")
                var = next(iter(vars_), None)
                x = Symbol(var or "x", real=True)
                combined = 1
                for item in parsed:
                    combined = expand(combined * (item.sides[0] - item.sides[1]))
                    if degree(combined, x) > 4:
                        raise Unsupported("polynomial degree exceeds four")
                return Line(raw, (combined, parse("0").sides[0]), var)
        raise


def compare(previous, current, variable):
    a, b = previous.sides, current.sides
    if len(a) != len(b):
        return "UNSUPPORTED"
    if len(a) == 1:
        return "VALID" if a == b else "INVALID"
    symbol = Symbol(variable or "x", real=True)
    p, q = (Poly(left - right, symbol) for left, right in (a, b))
    if p == q or (not p.is_zero and not q.is_zero and p * q.LC() == q * p.LC()):
        return "VALID"
    if all(1 <= poly.degree() <= 2 for poly in (p, q)):
        if set(p.real_roots()) != set(q.real_roots()):
            return "INVALID"
        return "UNCERTAIN"
    return "UNSUPPORTED"


def compare_lines(prev_raw, curr_raw):
    """Safely compare two raw math lines without raising on unsupported notation."""
    try:
        prev = parse_step(prev_raw)
        curr = parse_step(curr_raw)
        if prev.variable and curr.variable and prev.variable != curr.variable:
            return "UNSUPPORTED"
        return compare(prev, curr, prev.variable or curr.variable)
    except Unsupported:
        return "UNSUPPORTED"


def _split_branches_valid(previous, steps, start_idx, variable):
    """Check if a degree-2 equation splits cleanly into two degree-1 root branches."""
    if len(previous.sides) != 2:
        return False
    symbol = Symbol(variable or "x", real=True)
    p = Poly(previous.sides[0] - previous.sides[1], symbol)
    if p.degree() != 2:
        return False
    roots = set(p.real_roots())
    if len(roots) != 2:
        return False
    seen_roots = set()
    active_root = None
    for raw in steps[start_idx:]:
        try:
            cur = parse_step(raw)
        except Unsupported:
            return False
        if len(cur.sides) != 2 or (cur.variable and variable and cur.variable != variable):
            return False
        q = Poly(cur.sides[0] - cur.sides[1], symbol)
        if q.degree() != 1:
            return False
        cur_roots = set(q.real_roots())
        if not cur_roots.issubset(roots):
            return False
        seen_roots |= cur_roots
        active_root = cur_roots
    return seen_roots == roots and active_root is not None


def analyze(question, steps):
    first_error = None
    transitions = []
    try:
        previous = parse_step(question)
        variable = previous.variable
    except Unsupported:
        return dict(status="UNSUPPORTED", first_error=None, transitions=[])
    split_mode = False
    for index, raw in enumerate(steps, 1):
        try:
            current = parse_step(raw)
            if current.variable and variable and current.variable != variable:
                raise Unsupported("variable changed")
            variable = variable or current.variable
            if split_mode:
                status = "VALID"
            else:
                status = compare(previous, current, variable) if previous else "UNSUPPORTED"
                if (
                    status == "INVALID"
                    and not first_error
                    and previous
                    and _split_branches_valid(previous, steps, index - 1, variable)
                ):
                    status = "VALID"
                    split_mode = True
            previous = current
        except Unsupported:
            previous = None
            status = "UNSUPPORTED"
        if first_error:
            status = "DEPENDENT_CONTINUATION" if status == "VALID" else "PAUSED"
        elif status == "INVALID":
            first_error = index
        transitions.append(dict(step=index, status=status))
        if status in ("UNCERTAIN", "UNSUPPORTED"):
            return dict(status=status, first_error=None, transitions=transitions)
    overall = "ERROR_FOUND" if first_error else "NO_ERROR_IN_SUPPORTED_STEPS"
    q_norm = _norm_text(question)
    if not steps or all(_norm_text(s) == q_norm for s in steps):
        overall = "NO_ATTEMPT"
    return dict(status=overall, first_error=first_error, transitions=transitions)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("question")
    cli.add_argument("steps", nargs="*")
    args = cli.parse_args()
    print(json.dumps(analyze(args.question, args.steps), indent=2))
