"""
Tagged text – the common format between the extractor and every output (IDML, EPUB, …).

  is_tagged(path)                          -> True for reviewed tagged text (@style lines)
  read(path, paragraph_styles, aliases)    -> [{"name", "opts", "paras": [(key, text, line)]}]
                                              an image line "@img path | alt" gives (IMAGE, "path | alt", line)
  char_flags(text, char_styles, typo)      -> (plain, [frozenset of character-style keys per char])
  runs(text, char_styles, typo)            -> [(frozenset(keys), text)]  consecutive chars merged
  effective(paragraph_styles, key, prop)   -> value following "based" up to _base
  wrap(paragraph_styles, key)              -> (balance, no_runts, warning or None)

The syntax is described in references/tagged-text.md. Typography (typo = a pack from
typography.load) is applied here, so every output gets exactly the same characters and the
same "nb" / "url" spans.
"""
import re
import sys
from pathlib import Path

LSEP = "\u2028"                     # <br> – forced line break
IMAGE = "img"                       # @img path | alt text – an image, not a paragraph style
BALANCE_KEYS = re.compile(r"^(h\d|perex|quote|vyzva|foto|caption|obalka)")
LIST_KEYS = re.compile(r"^(odr|cis|ul|ol)")


def is_tagged(path):
    """A .txt file whose every non-comment line is a story head or an @style paragraph."""
    path = Path(path)
    if path.suffix.lower() != ".txt":
        return False
    lines = [x for x in path.read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")]
    return bool(lines) and all(x.startswith(("@", "=== ")) for x in lines)


def read(path, paragraph_styles, aliases=None):
    """Stories with their options and paragraphs. Unknown styles stop with the line number."""
    aliases = aliases or {}
    stories, cur = [], None
    for n, raw in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = raw.rstrip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("=== "):
            head, _, opts = line[4:].partition("|")
            o = dict(kv.split("=", 1) for kv in opts.split())
            cur = {"name": head.strip(), "opts": o, "paras": []}
            stories.append(cur)
            continue
        m = re.match(r"@([\w-]+)\s+(.*)$", line)
        if not m or cur is None:
            sys.exit(f"line {n}: unknown format: {line!r}")
        key = aliases.get(m.group(1), m.group(1))
        if key == IMAGE and IMAGE not in paragraph_styles:
            cur["paras"].append((IMAGE, m.group(2).strip(), n))
            continue
        if key not in paragraph_styles and key.endswith("k") and key[:-1] in paragraph_styles:
            key = key[:-1]                    # e.g. odrk → odr when the preset has no "last item" style
        if key not in paragraph_styles:
            sys.exit(f"line {n}: unknown paragraph style @{m.group(1)}")
        cur["paras"].append((key, m.group(2), n))
    return stories


def parse_inline(text, char_styles, typo=None):
    """Strip {key:…} tags; return the plain text and the set of open tags per character.
    <br> becomes U+2028 and <tab> a tab; typo.normalize runs before the tags are removed."""
    keys = "|".join(re.escape(k) for k in char_styles if "+" not in k)
    text = text.replace("<br>", LSEP).replace("<tab>", "\t")
    if typo:
        text = typo.normalize(text)
    chars, flags, stack, i = [], [], [], 0
    while i < len(text):
        m = re.match(r"\{(" + keys + "):", text[i:]) if keys else None
        if m:
            stack.append(m.group(1)); i += m.end(); continue
        if text[i] == "}" and stack:
            stack.pop(); i += 1; continue
        chars.append(text[i]); flags.append(frozenset(stack)); i += 1
    if stack:
        raise ValueError(f"unclosed tag in: {text}")
    return "".join(chars), flags


def char_flags(text, char_styles, typo=None):
    """parse_inline + typo.apply: no-break characters in place, and the "nb" / "url" spans
    the typography found added to the flags."""
    plain, flags = parse_inline(text, char_styles, typo)
    if typo:
        plain2, spans = typo.apply(plain)
        assert len(plain2) == len(plain)
        flags = list(flags)
        for a, b, kind in spans:
            for k in range(a, b):
                flags[k] = flags[k] | {kind}
        plain = plain2
    return plain, flags


def runs(text, char_styles, typo=None):
    plain, flags = char_flags(text, char_styles, typo)
    out = []
    for ch, f in zip(plain, flags):
        if out and out[-1][0] == f:
            out[-1][1] += ch
        else:
            out.append([f, ch])
    return [(f, t) for f, t in out]


def effective(paragraph_styles, key, prop, default=None):
    """Effective value of a style property, following "based" up to _base."""
    seen = set()
    while key and key not in seen:
        seen.add(key)
        p = paragraph_styles[key]
        if prop in p:
            return p[prop]
        key = p.get("based", "_base" if key != "_base" else None)
    return default


def wrap(paragraph_styles, key):
    """Balanced text, decided once for every output.
    balance  → web text-wrap: balance / InDesign Balance Ragged Lines; default on for
               headings, lead, quotes, captions (not for justified styles or lists)
    no_runts → web text-wrap: pretty / InDesign GREP style keeping the last two words
               together; default on for justified text and lists.
    Both can be set per style in styles.json ("balance", "no_runts")."""
    if key == "_base":
        return False, False, None
    p = paragraph_styles[key]
    justified = "Justified" in effective(paragraph_styles, key, "just", "LeftAlign")
    is_list = bool(effective(paragraph_styles, key, "list"))
    balance = p.get("balance", bool(BALANCE_KEYS.match(key)) and not justified and not is_list)
    warning = None
    if balance and justified:
        warning = f"@{key}: balance has no effect on a justified style – not written"
        balance = False
    runts = p.get("no_runts", justified or bool(LIST_KEYS.match(key)) or is_list)
    return balance, runts, warning
