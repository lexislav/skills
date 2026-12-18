"""
Small TOML reader – fallback for Python < 3.11, which has no tomllib.

Covers what the language files use: [table], [[array of tables]], bare or quoted keys,
"basic" and 'literal' strings, integers, floats, booleans, and (multi-line) arrays.
Not covered: inline tables, dates, multi-line strings, dotted keys.
"""
import re

_ESC = {"b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r", '"': '"', "\\": "\\"}


class TOMLDecodeError(ValueError):
    pass


def loads(text):
    p = _Parser(text)
    return p.parse()


class _Parser:
    def __init__(self, s):
        self.s, self.i, self.line = s, 0, 1

    def err(self, msg):
        raise TOMLDecodeError(f"line {self.line}: {msg}")

    def peek(self):
        return self.s[self.i] if self.i < len(self.s) else ""

    def skip(self, newlines=False):
        while self.i < len(self.s):
            c = self.s[self.i]
            if c in " \t\r" or (newlines and c == "\n"):
                self.line += c == "\n"
                self.i += 1
            elif c == "#":
                while self.i < len(self.s) and self.s[self.i] != "\n":
                    self.i += 1
            else:
                break

    def parse(self):
        root = cur = {}
        while True:
            self.skip(newlines=True)
            if self.i >= len(self.s):
                return root
            if self.s.startswith("[[", self.i):
                self.i += 2
                name = self.key()
                self.expect("]]")
                cur = {}
                root.setdefault(name, []).append(cur)
            elif self.peek() == "[":
                self.i += 1
                name = self.key()
                self.expect("]")
                cur = root.setdefault(name, {})
            else:
                k = self.key()
                self.skip()
                self.expect("=")
                self.skip()
                cur[k] = self.value()
            self.skip()
            if self.i < len(self.s) and self.peek() != "\n":
                self.err(f"unexpected {self.peek()!r}")

    def expect(self, tok):
        self.skip()
        if not self.s.startswith(tok, self.i):
            self.err(f"expected {tok!r}")
        self.i += len(tok)

    def key(self):
        self.skip()
        c = self.peek()
        if c in "\"'":
            return self.string()
        m = re.compile(r"[A-Za-z0-9_-]+").match(self.s, self.i)
        if not m:
            self.err("expected a key")
        self.i = m.end()
        return m.group(0)

    def value(self):
        c = self.peek()
        if c in "\"'":
            return self.string()
        if c == "[":
            return self.array()
        m = re.compile(r"true|false|[+-]?\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?").match(self.s, self.i)
        if not m:
            self.err("expected a value")
        self.i = m.end()
        v = m.group(0)
        if v in ("true", "false"):
            return v == "true"
        v = v.replace("_", "")
        return float(v) if any(x in v for x in ".eE") else int(v)

    def string(self):
        q = self.peek()
        self.i += 1
        out = []
        while True:
            if self.i >= len(self.s) or self.s[self.i] == "\n":
                self.err("unterminated string")
            c = self.s[self.i]
            self.i += 1
            if c == q:
                return "".join(out)
            if c == "\\" and q == '"':
                e = self.s[self.i]
                self.i += 1
                if e in _ESC:
                    out.append(_ESC[e])
                elif e in "uU":
                    n = 4 if e == "u" else 8
                    out.append(chr(int(self.s[self.i:self.i + n], 16)))
                    self.i += n
                else:
                    self.err(f"bad escape \\{e}")
            else:
                out.append(c)

    def array(self):
        self.i += 1
        items = []
        while True:
            self.skip(newlines=True)
            if self.peek() == "]":
                self.i += 1
                return items
            items.append(self.value())
            self.skip(newlines=True)
            if self.peek() == ",":
                self.i += 1
            elif self.peek() != "]":
                self.err("expected , or ]")
