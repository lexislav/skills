"""
Multilingual typography for layout programs (InDesign / Affinity).

Two layers per language:

  1. common rules, driven by languages/languages.toml (ported from Station0's
     Typography): quotes, apostrophes, ellipsis, dashes, one-letter words, number +
     unit, § and number abbreviations, ordinals and dates, digit grouping, French
     punctuation spacing;
  2. extras from languages/<code>/rules.toml – regex rules with examples that run
     as tests (Czech: legal forms, titles, initials, postcodes, phones, …).

  pack = load("cs", {"numbers": False})       # options as in styles.json "typography"
  pack.indesign_language                       -> "$ID/Czech"
  pack.normalize(tagged_text)                  -> text  (may change length; inline tags kept)
  pack.apply(plain_text)                       -> (text, spans)  same length; spans [(a, b, "nb"|"url")]
  pack.leftovers(plain_text)                   -> [str]

Example notation: ~ = no-break space U+00A0 (InDesign ~S), ^ = fixed no-break space U+202F (~s).
"""
from __future__ import annotations

import re
import sys

try:
    import tomllib                       # Python 3.11+
except ModuleNotFoundError:              # older Python (e.g. macOS /usr/bin/python3 3.9)
    import mini_toml as tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "languages"
NB, NNB = "\u00a0", "\u202f"
CHARS = {"nbsp": NB, "fixed": NNB}
SHOW = {NB: "~", NNB: "^"}
OPTIONS = ("quotes", "nbsp", "words", "dashes", "ellipsis", "numbers", "punctuation", "rules")

# Units and currencies bound to the number before them (Station0 list)
UNITS = ("Kč|CZK|EUR|USD|GBP|PLN|HUF|zł|Ft|€|\\$|£|%|‰|°C|°F|°|"
         "km|m|cm|mm|µm|m²|m³|km²|ha|kg|g|mg|t|l|ml|dl|cl|hl|"
         "h|hod|min|s|ms|kB|MB|GB|TB|kb|Mb|Gb|B|W|kW|kWh|MW|MWh|V|kV|A|mA|mAh|Hz|kHz|MHz|GHz|"
         "px|pt|dpi|ks|mil|mld|tis|Mio|Mrd")
SP = "[ \u00a0\u202f]"
LETTER = r"[^\W\d_]"
OPENING = set(" \t\u2028\u00a0\u202f([{/-–—„‚«‹»›“‘")       # a straight quote after these opens
TAG = re.compile(r"\{[\w+-]+:|\}")                          # inline markup of tagged text
URL = r"(?:https?://)?www\.[^\s,()]+|https?://[^\s,()]+|[\w.\-]+@[\w\-]+(?:\.[\w\-]+)+"


def show(s):
    return "".join(SHOW.get(c, c) for c in s)


def unshow(s):
    return s.replace("~", NB).replace("^", NNB)


def _table(root=ROOT):
    p = Path(root) / "languages.toml"
    return tomllib.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


@dataclass
class Pack:
    code: str
    name: str = ""
    indesign_language: str | None = None
    common: dict | None = None            # resolved common options; None = no common rules
    normalize_rules: list = field(default_factory=list)
    rules: list = field(default_factory=list)
    nobreak: list = field(default_factory=list)
    url: dict | None = None
    checks: list = field(default_factory=list)
    path: Path | None = None
    hyphenate_min: int = 3

    @property
    def active(self):
        return self.common is not None or self.path is not None

    # ================================================================ normalize
    def normalize(self, s):
        """Length-changing clean-ups on tagged text. Inline tags and URLs are left alone;
        quotes see across tags ({b:"x"} still gets an opening quote)."""
        if self.common:
            parts = re.split(f"({TAG.pattern}|{self.url_pattern()})", s)
            out, prev = [], ""
            for i, part in enumerate(parts):
                if not part:
                    continue
                if i % 2:                                   # tag or URL: keep
                    out.append(part)
                    if not TAG.fullmatch(part):
                        prev = part[-1]
                    continue
                new = self._common_normalize(part, prev)
                out.append(new)
                prev = part[-1]
            s = "".join(out)
        for r in self.normalize_rules:
            s = r["re"].sub(r["replace"], s)
        return s

    def url_pattern(self):
        return self.url["pattern_expanded"] if self.url else URL

    def _common_normalize(self, s, prev):
        r = self.common
        if r["ellipsis"]:
            s = re.sub(r"(?<!\.)\.\.\.(?!\.)", "…", s)
        if r["dashes"]:
            s = s.replace("---", "—").replace("--", "–")
            # spaced hyphen or dash between words → no-break space + language dash
            s = _with_prev(s, prev, lambda t: re.sub(r"(?<=\S)[ \u00a0]+[-–—] +(?=\S)", NB + r["dash"] + " ", t))
        if r["quotes"]:
            s = self._quotes(s, prev, r["quotes"])
        if r["punctuation"]:                                # French
            s = re.sub(r"«[ \u00a0]*", "«" + NNB, s)
            s = re.sub(r"[ \u00a0]*»", NNB + "»", s)
            s = _with_prev(s, prev, lambda t: re.sub(r"(?:(?<=[^\W_])|(?<=[»)\]’”…]))[ \u00a0\u202f]*([;!?])", NNB + r"\1", t))
            s = _with_prev(s, prev, lambda t: re.sub(r"(?:(?<=[^\W\d_])|(?<=[»)\]’”…]))[ \u00a0\u202f]*:(?![\d/])", NB + ":", t))
        if r["numbers"]:
            s = self._group_long_numbers(s, prev)
        return s

    @staticmethod
    def _quotes(s, prev, chars):
        if '"' not in s and "'" not in s:
            return s
        d_open, d_close, s_open, s_close = chars
        out = []
        for i, c in enumerate(s):
            if c not in "\"'":
                out.append(c)
                continue
            before = out[-1] if out else prev
            after = s[i + 1] if i + 1 < len(s) else ""
            opening = (before == "" or before in OPENING) and not (after and after.isspace())
            if c == "'":
                if before and before.isalnum() and after.isalpha():
                    out.append("’")                         # don't, rock'n'roll
                elif opening:
                    out.append(s_open)
                elif before == "" or before.isspace():
                    out.append("’")                         # '90s
                else:
                    out.append(s_close)
            else:
                out.append(d_open if opening else d_close)
        return "".join(out)

    def _group_long_numbers(self, s, prev):
        g = self.common["group"]
        ids = self.common["ids"]
        id_alt = rf"(?P<id>(?<![^\W\d_])(?i:{ids})\.?:?[ \u00a0]*\d+)|" if ids else ""
        pat = id_alt + r"(?<![\w.,/\-+#:])(?P<n>\d{5,})(?![\w/\-]|[.,:]\d)"

        def sub(m):
            if not m.group("n"):
                return m.group(0)
            d = m.group("n")
            head = len(d) % 3 or 3
            return d[:head] + "".join(g + d[k:k + 3] for k in range(head, len(d), 3))
        return _with_prev(s, prev, lambda t: re.sub(pat, sub, t))

    # ================================================================ apply
    def apply(self, s):
        out = list(s)

        def mark(pattern, text, group=1, ch=NB, flags=0):
            for m in re.finditer(pattern, text, flags):
                for k in range(m.start(group), m.end(group)):
                    if text[k] == " ":
                        out[k] = ch
        r = self.common
        if r and r["nbsp"]:
            if r["words"]:
                letters = re.escape(r["words"] + r["words"].upper())
                # both of "a v Praze": the lookbehind only needs a non-word before the letter
                mark(rf"(?<![\w\-’'])[{letters}]( )", s)
            # units that are also one-letter words of the language (cs "s") are ambiguous:
            # "v roce 2021 s nesmírnou…" – leave those to the one-letter-word rule
            units = "|".join(u for u in UNITS.split("|") if u.lower() not in r["words"] or len(u) > 1)
            mark(rf"(?<=\d)( )(?=(?:{units})(?![^\W_]))", s)
            mark(r"[§¶]( )(?=\d)", s)
            if r["abbr"]:
                mark(rf"(?<!\w)(?:{r['abbr']})\.?( )(?=\d)", s)
            if r["ordinals"]:
                for m in re.finditer(r"(?<![\w.])\d{1,2}\.( )(?=\d{1,2}\.|[^\W\d_])", s):
                    nxt = s[m.end():m.end() + 1]
                    if nxt.isdigit() or nxt.islower():
                        out[m.start(1)] = NB
        if r and r["numbers"] and r["group"] in (" ", NB, NNB):
            # groups typed with spaces: 1 500, 12 345,50, 777 123 456
            for m in re.finditer(r"(?<![\w.,/\-+#:])\d{1,3}(?:" + SP + r"\d{3})+(?!\w|[.:]\d)", s):
                for k in range(m.start(), m.end()):
                    if s[k] in " \u00a0\u202f":
                        out[k] = r["group"]
        # extras: regex rules from rules.toml, matched on the original text, later ones win
        for rule in self.rules:
            ch = CHARS[rule.get("char", "nbsp")]
            mark(rule["re"], s, rule.get("group", 1), ch)
        s2 = "".join(out)
        spans = []
        for rule in self.nobreak:
            spans += [(m.start(), m.end(), "nb") for m in rule["re"].finditer(s2)]
        url = self.url or {"re": re.compile(URL.rsplit("|", 1)[0]), "short": 32, "trim": ".:;"}
        for m in url["re"].finditer(s2):
            a, b = m.start(), m.end()
            while b > a and s2[b - 1] in url.get("trim", ".:;"):
                b -= 1
            spans.append((a, b, "nb" if b - a <= url.get("short", 32) else "url"))
        if not self.nobreak and self.common:        # e-mails always stay whole
            spans += [(m.start(), m.end(), "nb") for m in re.finditer(r"[\w.\-]+@[\w\-]+(?:\.[\w\-]+)+", s2)]
        return s2, spans

    # ================================================================ leftovers
    def leftovers(self, s):
        notes = []

        def note(msg, m):
            ctx = s[max(0, m.start() - 15):m.end() + 15]
            notes.append(f"{msg}: …{show(ctx)}…")
        r = self.common
        if r:
            for m in re.finditer(r"[\"']", s):
                note("straight quote", m)
            for m in re.finditer(r"\S [-–—] ", s) if r["dashes"] else ():
                note("dash after a breakable space", m)
            for m in re.finditer(r"(?<!\.)\.\.\.(?!\.)", s) if r["ellipsis"] else ():
                note("three dots", m)
            for m in re.finditer(r"\S {2,}\S", s):
                note("double space", m)
            if r["nbsp"] and r["words"]:
                letters = re.escape(r["words"] + r["words"].upper())
                for m in re.finditer(rf"(?<![\w\-’'])[{letters}] ", s):
                    note("one-letter word followed by a plain space", m)
        for c in self.checks:
            for m in c["re"].finditer(s):
                note(c["message"], m)
        return notes

    # ================================================================ tests
    def test(self):
        """Run every example in rules.toml. Returns failure messages."""
        fails = []
        for r in self.normalize_rules:
            for inp, exp in r.get("examples", []):
                got = show(self.normalize(inp))
                if got != exp:
                    fails.append(f"[{self.code}] normalize {r['id']}: {inp!r} -> {got!r}, expected {exp!r}")
        for r in self.rules:
            for inp, exp in r.get("examples", []):
                got = show(self.apply(inp)[0])
                if got != exp:
                    fails.append(f"[{self.code}] rule {r['id']}: {inp!r}\n      got      {got!r}\n      expected {exp!r}")
            for inp in r.get("counter", []):
                if r["re"].search(inp):
                    fails.append(f"[{self.code}] rule {r['id']} must not match {inp!r}")
        for r in self.nobreak + ([self.url] if self.url else []):
            for ex in r.get("examples", []):
                inp, keep, kind = ex[0], ex[1], ex[2] if len(ex) > 2 else "nb"
                txt, spans = self.apply(unshow(inp))
                want = unshow(keep)
                a = txt.find(want)
                if a < 0 or (a, a + len(want), kind) not in spans:
                    got = [(show(txt[x:y]), k) for x, y, k in spans]
                    fails.append(f"[{self.code}] nobreak {r['id']}: {inp!r} should keep {keep!r} as {kind}, spans {got}")
        for c in self.checks:
            for inp in c.get("examples", []):
                if not c["re"].search(unshow(inp)):
                    fails.append(f"[{self.code}] check {c['id']} should flag {inp!r}")
            for inp in c.get("counter", []):
                if c["re"].search(unshow(inp)):
                    fails.append(f"[{self.code}] check {c['id']} must not flag {inp!r}")
        return fails

    def full(self, s):
        """normalize + apply, for tests and the command line."""
        return self.apply(self.normalize(s))[0]


def _with_prev(s, prev, fn):
    """Run fn with the previous character as context (lookbehinds see across tags)."""
    if not prev:
        return fn(s)
    return fn(prev + s)[len(prev):]


# ==================================================================== load
def _expand(pattern, vars_):
    def sub(m):
        k = m.group(1)
        if k not in vars_:
            raise KeyError(f"unknown variable {{{{{k}}}}}")
        return vars_[k]
    for _ in range(5):
        new = re.sub(r"\{\{(\w+)\}\}", sub, pattern)
        if new == pattern:
            break
        pattern = new
    return pattern


def _compile(items, vars_, where):
    out = []
    for i, r in enumerate(items):
        rid = r.get("id", f"{where}#{i + 1}")
        r = dict(r, id=rid)
        try:
            r["pattern_expanded"] = _expand(r["pattern"], vars_)
            r["re"] = re.compile(r["pattern_expanded"])
        except (re.error, KeyError) as e:
            raise ValueError(f"{where} {rid}: bad pattern: {e}") from None
        out.append(r)
    return out


def resolve(code, options=None, table=None):
    """Common options for a language: table entry merged with styles.json "typography"."""
    table = _table() if table is None else table
    options = dict(options or {})
    base = table.get(code) or table.get(code.split("-")[0])
    if base is None and not options.get("quotes"):
        return None, None
    base = base or {"quotes": "“”‘’", "dash": "–", "group": "nbsp"}
    g = base.get("group", "nbsp")
    r = {
        "quotes": base.get("quotes", ""), "nbsp": True, "words": base.get("words", ""),
        "ordinals": base.get("ordinals", False), "abbr": base.get("abbr", ""), "dashes": True,
        "dash": base.get("dash", "–"), "ellipsis": True, "numbers": base.get("numbers", False),
        "ids": base.get("ids", ""), "group": CHARS.get(g, g), "punctuation": base.get("punctuation", False),
    }
    for k, v in options.items():
        if k == "quotes":
            r["quotes"] = v if isinstance(v, str) and len(v) == 4 else (r["quotes"] if v else "")
        elif k == "words":
            r["words"] = v if isinstance(v, str) else (r["words"] if v else "")
        elif k == "numbers":
            if isinstance(v, str) and v:
                r["numbers"], r["group"] = True, CHARS.get(v, v)
            else:
                r["numbers"] = bool(v)
        elif k in ("nbsp", "dashes", "ellipsis", "punctuation"):
            r[k] = bool(v)
        elif k == "rules":
            pass
        else:
            raise ValueError(f"unknown typography option {k!r} (allowed: {', '.join(OPTIONS)})")
    return r, base


def load(code, options=None, root=ROOT):
    """Language pack: common rules (languages.toml) + extras (languages/<code>/rules.toml).
    options = styles.json "typography" dict; {"rules": false} drops the extras."""
    code = (code or "none").lower()
    options = dict(options or {})
    if code == "none":
        return Pack(code=code, indesign_language="$ID/[No Language]")
    table = _table(root)
    common, base = resolve(code, options, table)
    base = base or {}
    pack = Pack(code=code, name=code, common=common,
                indesign_language=base.get("indesign", f"$ID/{code}"),
                hyphenate_min=base.get("hyphenate_min", 3))
    path = Path(root) / code / "rules.toml"
    if not path.exists() or options.get("rules") is False:
        return pack
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    meta = data.get("meta", {})
    vars_ = {k: str(v) for k, v in data.get("vars", {}).items()}
    url = data.get("url")
    pack.name = meta.get("name", code)
    pack.indesign_language = meta.get("indesign_language", pack.indesign_language)
    pack.normalize_rules = _compile(data.get("normalize", []), vars_, "normalize")
    pack.rules = _compile(data.get("rule", []), vars_, "rule")
    pack.nobreak = _compile(data.get("nobreak", []), vars_, "nobreak")
    pack.url = _compile([dict(url, id="url")], vars_, "url")[0] if url else None
    pack.checks = _compile(data.get("check", []), vars_, "check")
    pack.path = path
    return pack


def available(root=ROOT):
    """Codes with an extras file (rules.toml)."""
    return sorted(p.parent.name for p in Path(root).glob("*/rules.toml") if not p.parent.name.startswith("_"))


def languages(root=ROOT):
    """Codes with common rules (languages.toml)."""
    return sorted(_table(root))


if __name__ == "__main__":
    # python3 typography.py cs 'Řekl "ahoj" a v Praze koupil 5 kg za 100 Kč.'
    pk = load(sys.argv[1])
    t2, sp = pk.apply(pk.normalize(" ".join(sys.argv[2:])))
    print(show(t2))
    for a, b, k in sp:
        print(f"  {k}: {show(t2[a:b])}")
    for n in pk.leftovers(t2):
        print("  !", n)
