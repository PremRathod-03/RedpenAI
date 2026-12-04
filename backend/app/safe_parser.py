"""Parse bounded handwritten algebra without interpreting Python source."""

import re
from dataclasses import dataclass
from sympy import Integer, Symbol, expand, degree

TOKEN = re.compile(r"[0-9]+|[a-zA-Z]|[()+*=^-]|[ \t]+")
NORMALIZE = str.maketrans(
    {"−": "-", "–": "-", "—": "-", "×": "*", "·": "*", "²": "^2", "³": "^3"}
)


class Unsupported(ValueError):
    pass


@dataclass
class Line:
    raw: str
    sides: tuple
    variable: str | None


class Parser:
    def __init__(self, raw):
        if len(raw) > 160:
            raise Unsupported("line too long")
        source = raw.translate(NORMALIZE).replace("**", "^")
        tokens = TOKEN.findall(source)
        if "".join(tokens) != source:
            raise Unsupported("unknown symbol")
        self.tokens = [t for t in tokens if not t.isspace()]
        if len(self.tokens) > 80:
            raise Unsupported("too many tokens")
        names = {t for t in self.tokens if t.isalpha()}
        if len(names) > 1:
            raise Unsupported("multiple variables")
        self.name = next(iter(names), None)
        self.x = Symbol(self.name or "x", real=True)
        self.pos = 0
        self.depth = 0

    def peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else ""

    def take(self):
        token = self.peek()
        self.pos += 1
        return token

    def bounded(self, expr):
        if degree(expr, self.x) > 4:
            raise Unsupported("polynomial degree exceeds four")
        expr = expand(expr)
        if any(abs(int(n)).bit_length() > 128 for n in expr.atoms(Integer)):
            raise Unsupported("coefficient too large")
        return expr

    def factor(self):
        token = self.take()
        if token in ("+", "-"):
            value = self.factor()
            return -value if token == "-" else value
        if token == "(":
            self.depth += 1
            if self.depth > 8:
                raise Unsupported("nesting exceeds eight")
            value = self.expression()
            if self.take() != ")":
                raise Unsupported("missing closing parenthesis")
            self.depth -= 1
        elif token.isdigit() and int(token) <= 10000:
            value = Integer(token)
        elif token == self.name:
            value = self.x
        else:
            raise Unsupported("expected a number, variable or parenthesis")
        if self.peek() == "^":
            self.take()
            exponent = self.take()
            if exponent not in ("0", "1", "2", "3", "4"):
                raise Unsupported("unsupported exponent")
            value = self.bounded(value ** int(exponent))
        return value

    def term(self):
        value = self.factor()
        while self.peek():
            if self.peek() == "*":
                self.take()
            elif self.peek() == "(" and (
                self.tokens[self.pos - 1].isdigit()
                or self.tokens[self.pos - 1] in (")", self.name)
            ):
                pass
            elif self.peek().isalpha() and (
                self.tokens[self.pos - 1].isdigit()
                or self.tokens[self.pos - 1] == ")"
            ):
                pass
            else:
                break
            value = self.bounded(value * self.factor())
        return value

    def expression(self):
        value = self.term()
        while self.peek() in ("+", "-"):
            op = self.take()
            term = self.term()
            value = self.bounded(value + term if op == "+" else value - term)
        return value


def parse(raw):
    parser = Parser(raw)
    sides = [parser.expression()]
    if parser.peek() == "=":
        parser.take()
        sides.append(parser.expression())
    if parser.peek():
        raise Unsupported("unexpected trailing notation")
    return Line(raw, tuple(sides), parser.name)
