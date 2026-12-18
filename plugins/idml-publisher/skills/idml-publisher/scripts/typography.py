"""
Language-pack typography engine for layout programs (InDesign / Affinity).

A language pack is a folder languages/<code>/ with rules.toml (see
languages/_template/rules.toml and references/language-packs.md). This module
loads it and offers:

  pack = load("cs")
  pack.indesign_language        -> "$ID/Czech"
  pack.normalize(text)          -> text   (may change length: quotes, dashes, …)
  pack.apply(text)              -> (text, spans)
        text  – same length as input; plain spaces replaced by no-break ones
        spans – [(start, end, kind)]; kind "nb" (keep together) or
                "url" (long URL: no hyphenation, may wrap after "/")
  pack.leftovers(text)          -> [str]  places the rules probably missed

Example notation used in rules.toml and the tests:
  ~  no-break space          U+00A0 (InDesign ~S, flexes in justified text)
  ^  fixed no-break space    U+202F (InDesign ~s, e.g. thousands separator)
"""
import re
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "languages"
CHARS = {"nbsp": " ", "fixed": " "}
SHOW = {" ": "~", " ": "^"}

# InDesign language ids for codes that have no pack (hyphenation only)
INDESIGN_LANG = {
    "cs": "$ID/Czech", "sk": "$ID/Slovak", "pl": "$ID/Polish",
    "en": "$ID/English: USA", "en-gb": "$ID/English: UK",
    "de": "$ID/German: 2006 Reform", "fr": "$ID/French", "none": None,
}


def show(s):
    """Make no-break characters visible with the example notation."""
    return "".join(SHOW.get(c, c) for c in s)


def unshow(s):
    return s.replace("~", " ").replace("^", " ")


@dataclass
class Pack:
    code: str
    name: str = ""
    indesign_language: str | None = None
    normalize_rules: list = field(default_factory=list)
    rules: list = field(default_factory=list)
    nobreak: list = field(default_factory=list)
    url: dict | None = None
    checks: list = field(default_factory=list)
    path: Path | None = None

    # ---------------------------------------------------------------- run
    def normalize(self, s):
        for r in self.normalize_rules:
            s = r["re"].sub(r["replace"], s)
        return s

    def apply(self, s):
        out = list(s)
        for r in self.rules:
            ch = CHARS[r.get("char", "nbsp")]
            g = r.get("group", 1)
            for m in r["re"].finditer(s):
                for k in range(m.start(g), m.end(g)):
                    if s[k] == " ":
                        out[k] = ch
        s2 = "".join(out)
        spans = []
        for r in self.nobreak:
            spans += [(m.start(), m.end(), "nb") for m in r["re"].finditer(s2)]
        if self.url:
            for m in self.url["re"].finditer(s2):
                a, b = m.start(), m.end()
                while b > a and s2[b - 1] in self.url.get("trim", ".:;"):
                    b -= 1
                spans.append((a, b, "nb" if b - a <= self.url.get("short", 32) else "url"))
        return s2, spans

    def leftovers(self, s):
        notes = []
        for c in self.checks:
            for m in c["re"].finditer(s):
                ctx = s[max(0, m.start() - 15):m.end() + 15]
                notes.append(f"{c['message']}: …{show(ctx)}…")
        return notes

    # ---------------------------------------------------------------- tests
    def test(self):
        """Run every example in the pack. Returns a list of failure messages."""
        fails = []
        for r in self.normalize_rules:
            for inp, exp in r.get("examples", []):
                got = self.normalize(inp)
                if got != exp:
                    fails.append(f"[{self.code}] normalize {r['id']}: {inp!r} -> {got!r}, expected {exp!r}")
        for r in self.rules:
            for inp, exp in r.get("examples", []):
                got = show(self.apply(inp)[0])
                if got != exp:
                    fails.append(f"[{self.code}] rule {r['id']}: {inp!r}\n      got      {got!r}\n      expected {exp!r}")
            for inp in r.get("counter", []):
                if r["re"].search(inp):          # counter-examples test this rule alone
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


# -------------------------------------------------------------------- load
def _expand(pattern, vars_):
    def sub(m):
        k = m.group(1)
        if k not in vars_:
            raise KeyError(f"unknown variable {{{{{k}}}}}")
        return vars_[k]
    for _ in range(5):                      # variables may use other variables
        new = re.sub(r"\{\{(\w+)\}\}", sub, pattern)
        if new == pattern:
            break
        pattern = new
    return pattern


def _compile(items, vars_, where, need_examples=True):
    out = []
    for i, r in enumerate(items):
        rid = r.get("id", f"{where}#{i + 1}")
        r = dict(r, id=rid)
        try:
            r["re"] = re.compile(_expand(r["pattern"], vars_), re.M if r.get("multiline") else 0)
        except (re.error, KeyError) as e:
            raise ValueError(f"{where} {rid}: bad pattern: {e}") from None
        if "examples" in r:
            r["examples"] = [[unshow(x) if j == 0 and where == "rule" else x for j, x in enumerate(ex)]
                             if isinstance(ex, list) else ex for ex in r["examples"]]
        out.append(r)
    return out


def load(code, root=ROOT):
    """Load languages/<code>/rules.toml. Unknown code -> empty pack (hyphenation only)."""
    path = Path(root) / code / "rules.toml"
    if not path.exists():
        return Pack(code=code, indesign_language=INDESIGN_LANG.get(code, code))
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    meta = data.get("meta", {})
    vars_ = {k: str(v) for k, v in data.get("vars", {}).items()}
    url = data.get("url")
    if url:
        url = _compile([dict(url, id="url")], vars_, "url")[0]
    return Pack(
        code=code,
        name=meta.get("name", code),
        indesign_language=meta.get("indesign_language", INDESIGN_LANG.get(code, code)),
        normalize_rules=_compile(data.get("normalize", []), vars_, "normalize"),
        rules=_compile(data.get("rule", []), vars_, "rule"),
        nobreak=_compile(data.get("nobreak", []), vars_, "nobreak"),
        url=url,
        checks=_compile(data.get("check", []), vars_, "check"),
        path=path,
    )


def available(root=ROOT):
    return sorted(p.parent.name for p in Path(root).glob("*/rules.toml") if not p.parent.name.startswith("_"))


if __name__ == "__main__":
    # quick try-out:  python3 typography.py cs "v roce 2025 jsme získali 31 234 130 Kč"
    pk = load(sys.argv[1])
    t = pk.normalize(" ".join(sys.argv[2:]))
    t2, sp = pk.apply(t)
    print(show(t2))
    for a, b, k in sp:
        print(f"  {k}: {show(t2[a:b])}")
    for n in pk.leftovers(t2):
        print("  !", n)
