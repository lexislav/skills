#!/usr/bin/env python3
"""
Build an EPUB 3 from tagged text + a styles file (the same files idml-publisher uses).

  python3 build_epub.py TEXT.txt STYLES.json [-o OUT.epub] [--lang cs]
                        [--title T] [--author A] [--cover IMAGE] [--id URN]

TEXT.txt syntax: references/tagged-text.md. One XHTML file per "=== story", a nav.xhtml
(and toc.ncx for older readers) built from the h1/h2 headings, one CSS file generated from
the paragraph and character styles. Writes OUT.epub and OUT_report.txt.
"""
import argparse
import datetime
import json
import os
import re
import sys
import uuid
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tagged  # noqa: E402
import typography  # noqa: E402

HDR = '<?xml version="1.0" encoding="UTF-8"?>\n'
XHTML_NS = 'xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"'
CSS_PATH = "css/book.css"
HEADING = re.compile(r"^h([1-6])$")
SKIP_KEYS = re.compile(r"^(pokyn|toc\d*|folio)$")      # designer notes, printed TOC, folio
CAPTION_KEYS = re.compile(r"^(foto|caption)")              # a caption right after @img → <figcaption>
A11Y_KEYS = ("accessMode", "accessModeSufficient", "accessibilityFeature", "accessibilityHazard",
             "accessibilitySummary")
TOC_TITLE = {"cs": "Obsah", "sk": "Obsah", "pl": "Spis treści", "de": "Inhalt", "fr": "Table des matières",
             "en": "Contents", "es": "Índice", "it": "Indice", "pt": "Índice", "nl": "Inhoud",
             "hu": "Tartalom", "ru": "Содержание", "uk": "Зміст", "sv": "Innehåll", "fi": "Sisällys",
             "da": "Indhold"}
MEDIA = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif",
         ".svg": "image/svg+xml", ".webp": "image/webp"}
WEIGHTS = [("thin", 100), ("hairline", 100), ("extralight", 200), ("ultralight", 200), ("light", 300),
           ("semibold", 600), ("demibold", 600), ("extrabold", 800), ("ultrabold", 800), ("heavy", 800),
           ("black", 900), ("medium", 500), ("bold", 700)]
SANS = re.compile(r"sans|grotesk|grotesque|helvetica|arial|gothic|futura|frutiger|univers|inter\b|roboto", re.I)


def q(v):
    return escape(str(v), {'"': "&quot;"})


def bcp47(code):
    """cs → cs, en-gb → en-GB"""
    parts = (code or "und").split("-")
    return "-".join([parts[0].lower()] + [p.upper() if len(p) == 2 else p for p in parts[1:]])


def ident(key):
    """A paragraph or character style key as a CSS class name."""
    k = re.sub(r"[^\w-]", "-", key)
    return k if re.match(r"[A-Za-z_]", k) else "s" + k


def num(x):
    return f"{round(x, 4):g}"


# ---------------------------------------------------------------- book
def apply_overrides(ps, epub):
    """E-book versions of print styles: "epub": {"align": {"RightAlign": "LeftAlign"}} maps
    alignments in every style; "epub": {"styles": {"h1": {"just": "CenterAlign"}}} overrides
    properties of single styles (applied after align)."""
    align = epub.get("align", {})
    styles = epub.get("styles", {})
    out = {}
    for key, p in ps.items():
        p = dict(p)
        if p.get("just") in align:
            p["just"] = align[p["just"]]
        p.update(styles.get(key, {}))
        out[key] = p
    unknown = set(styles) - set(ps)
    if unknown:
        sys.exit(f'"epub": "styles" names unknown paragraph styles: {", ".join(sorted(unknown))}')
    return out


class Book:
    def __init__(self, cfg, lang=None):
        d = cfg.get("document", {})
        self.cfg = cfg
        self.epub = cfg.get("epub", {})
        self.lang = (lang or d.get("language", "en")).lower()
        self.typo_opts = cfg.get("typography", {})
        self.ps = apply_overrides(cfg["paragraph_styles"], self.epub)
        self.aliases = cfg.get("aliases", {})
        self.cs = dict(cfg.get("character_styles", {}))
        self.cs.setdefault("nb", {"name": "No break", "nobreak": True})
        self.cs.setdefault("url", {"name": "Web address", "no_language": True})
        self.colors = cfg.get("colors", {})
        self.base_size = self.ps.get("_base", {}).get("size", 10)
        self.warnings = []
        self.images = []                  # (href, bytes, media type, has alt)
        self.src_dir = Path(".")
        self._packs = {}

    def pack(self, lang):
        """Typography pack for a language (None = no rules); per-language options may be
        given as "typography": {"de": {...}} next to the options for the main language."""
        lang = (lang or self.lang).lower()
        if lang not in self._packs:
            opts = {k: v for k, v in self.typo_opts.items() if not isinstance(v, dict)}
            opts.update(self.typo_opts.get(lang, {}))
            pk = typography.load(lang, opts)
            if not pk.active:
                print(f"note: no typography rules for '{lang}' – language attribute only")
            self._packs[lang] = pk if pk.active else None
        return self._packs[lang]

    def eff(self, key, prop, default=None):
        return tagged.effective(self.ps, key, prop, default)

    def included(self, key):
        """Designer notes, a printed TOC and folios are left out unless the style says "epub": true."""
        v = self.ps[key].get("epub")
        if v is None:
            return not SKIP_KEYS.match(key)
        return bool(v)

    def tag(self, key):
        m = HEADING.match(key)
        if m:
            return f"h{m.group(1)}"
        return "li" if self.eff(key, "list") else "p"

    # ---- CSS values
    def color(self, name):
        over = self.epub.get("colors", {})
        if name in over:
            return over[name]
        if name in ("Black", "Registration"):
            return "#000"
        if name == "Paper":
            return "#fff"
        if name not in self.colors:
            sys.exit(f"unknown colour: {name}")
        c, m, y, k = (v / 100 for v in self.colors[name])
        return "#%02x%02x%02x" % tuple(round(255 * (1 - v) * (1 - k)) for v in (c, m, y))

    def font_stack(self, family):
        own = self.epub.get("fonts", {}).get(family)
        if own:
            return own
        return f'"{family}", {"sans-serif" if SANS.search(family) else "serif"}'


def font_style(name):
    """InDesign font style name → CSS font-weight / font-style."""
    n = name.lower().replace(" ", "").replace("-", "")
    weight = next((w for word, w in WEIGHTS if word in n), 400)
    out = [f"font-weight: {weight}"]
    out.append(f"font-style: {'italic' if 'italic' in n or 'oblique' in n else 'normal'}")
    return out


# ---------------------------------------------------------------- CSS
def paragraph_css(book, key):
    """CSS declarations for one paragraph style, with everything inherited along "based"
    resolved (the _base style sits on body and is inherited the normal CSS way)."""
    chain, k = [], key
    while k and k != "_base" and k not in chain:
        chain.append(k)
        k = book.ps[k].get("based", "_base")
    p = {}
    for k in reversed(chain):
        p.update(book.ps[k])
    size = book.eff(key, "size", book.base_size)
    css = []
    if "font" in p:
        css.append(f"font-family: {book.font_stack(p['font'])}")
    if "style" in p:
        css += font_style(p["style"])
    if "size" in p:
        css.append(f"font-size: {num(size / book.base_size)}em")
    if "lead" in p or "size" in p:
        css.append(f"line-height: {num(book.eff(key, 'lead', size * 1.2) / size)}")
    if "just" in p:
        j = p["just"]
        css.append("text-align: " + ("justify" if "Justified" in j else
                                     {"RightAlign": "right", "CenterAlign": "center"}.get(j, "left")))
    if "hyph" in p:
        css += hyphens("auto" if p["hyph"] else "manual")
    if "caps" in p:
        css.append(f"text-transform: {'uppercase' if p['caps'] else 'none'}")
    if "track" in p:
        css.append(f"letter-spacing: {num(p['track'] / 1000)}em")
    if "color" in p:
        css.append(f"color: {book.color(p['color'])}")
    if "sb" in p:
        css.append(f"margin-top: {num(p['sb'] / size)}em")
    if "sa" in p:
        css.append(f"margin-bottom: {num(p['sa'] / size)}em")
    if not book.eff(key, "list"):            # in lists the marker takes the hanging indent
        if "li" in p:
            css.append(f"margin-left: {num(p['li'] / size)}em")
        if "fi" in p:
            css.append(f"text-indent: {num(p['fi'] / size)}em")
    if "ri" in p:
        css.append(f"margin-right: {num(p['ri'] / size)}em")
    if p.get("keepnext"):
        css += ["page-break-after: avoid", "break-after: avoid"]
    if p.get("keepall"):
        css += ["page-break-inside: avoid", "break-inside: avoid"]
    if p.get("start") in ("NextPage", "NextOddPage", "NextFrame"):
        css += ["page-break-before: always", "break-before: page"]
    balance, runts, warning = tagged.wrap(book.ps, key)
    if warning and warning not in book.warnings:
        book.warnings.append(warning)
    if balance:
        css.append("text-wrap: balance")
    elif runts:
        css.append("text-wrap: pretty")
    return css


def hyphens(v):
    return [f"-webkit-hyphens: {v}", f"-epub-hyphens: {v}", f"hyphens: {v}"]


def char_css(book, key):
    c = book.cs[key]
    css = []
    if "font" in c:
        css.append(f"font-family: {book.font_stack(c['font'])}")
    if "style" in c:
        css += font_style(c["style"])
    if "size" in c:
        css.append(f"font-size: {num(c['size'] / book.base_size)}em")
    if "color" in c:
        css.append(f"color: {book.color(c['color'])}")
    pos = c.get("position", "")
    if "Superscript" in pos or "Subscript" in pos:
        css += [f"vertical-align: {'super' if 'Super' in pos else 'sub'}", "font-size: 0.7em", "line-height: 0"]
    caps = c.get("caps")
    if caps in ("AllCaps", True):
        css.append("text-transform: uppercase")
    elif caps in ("SmallCaps", "CapToSmallCap", "OTSmallCaps"):
        css.append("font-variant: small-caps")
    parts = set(key.split("+"))
    if c.get("nobreak") or "nb" in parts:
        css.append("white-space: nowrap")
    if c.get("no_language") or "url" in parts:
        css += hyphens("none")
    return css


def build_css(book):
    b = book.ps.get("_base", {})
    body = [f"font-family: {book.font_stack(b.get('font', 'Georgia'))}"]
    body += font_style(b.get("style", "Regular"))
    body.append(f"line-height: {num(b.get('lead', book.base_size * 1.2) / book.base_size)}")
    j = b.get("just", "LeftAlign")
    body.append("text-align: " + ("justify" if "Justified" in j else
                                  {"RightAlign": "right", "CenterAlign": "center"}.get(j, "left")))
    body += hyphens("auto" if b.get("hyph", True) else "manual")
    body += ["orphans: 2", "widows: 2"]
    if "color" in b:
        body.append(f"color: {book.color(b['color'])}")
    out = ['@charset "UTF-8";\n/* Generated by epub-publisher from the styles file. Class = style key. */',
           "h1, h2, h3, h4, h5, h6, p, ul, ol, li, section, figure, figcaption { margin: 0; padding: 0; "
           "font-size: 1em; font-weight: inherit; font-style: inherit; }",
           "body {\n  " + ";\n  ".join(body) + ";\n}",
           "h1, h2, h3, h4, h5, h6 { page-break-after: avoid; break-after: avoid; }",
           "ul, ol { padding-left: 1.4em; }",
           "span.tab { display: inline-block; min-width: 1.5em; }",
           "section.cover { text-align: center; margin: 0; padding: 0; }",
           "section.cover img { max-width: 100%; max-height: 100vh; }",
           "figure.img { margin: 1em 0; text-align: center; page-break-inside: avoid; break-inside: avoid; }",
           "figure.img img { max-width: 100%; height: auto; }"]
    for key, p in book.ps.items():
        if key == "_base":
            continue
        tag, cls = book.tag(key), ident(key)
        out.append(f"/* {p.get('name', key)} */\n{tag}.{cls} {{\n  " + ";\n  ".join(paragraph_css(book, key) or ["/* – */"])
                   + ";\n}")
        if tag == "li":
            li = book.eff(key, "li")
            size = book.eff(key, "size", book.base_size)
            lst = [] if li is None else [f"padding-left: {num(li / size)}em"]
            if book.eff(key, "list") == "number":
                lst.append("list-style-type: decimal")
            else:
                bullet = book.eff(key, "bullet", "•")
                lst += ["list-style-type: disc", f'list-style-type: "{bullet}\\00A0\\00A0"']
            out.append(f"ul.{cls}, ol.{cls} {{\n  " + ";\n  ".join(lst) + ";\n}")
    for key in book.cs:
        sel = "span" + "".join("." + ident(k) for k in key.split("+"))
        out.append(f"/* {book.cs[key].get('name', key)} */\n{sel} {{\n  "
                   + ";\n  ".join(char_css(book, key) or ["/* – */"]) + ";\n}")
    extra = book.epub.get("css")
    if extra:
        out.append("/* from styles.json \"epub\".\"css\" */\n" + ("\n".join(extra) if isinstance(extra, list) else extra))
    return "\n\n".join(x for x in out if x) + "\n"


# ---------------------------------------------------------------- XHTML
def inline_xhtml(runs):
    out = []
    for flags, text in runs:
        s = escape(text)
        if "url" in flags:      # long URL: a break opportunity after each single "/"
            s = re.sub(r"(?<![/:])/(?!/)", "/<wbr/>", s)
        s = s.replace(tagged.LSEP, "<br/>").replace("\t", '<span class="tab"> </span>')
        if flags:
            s = f'<span class="{" ".join(ident(k) for k in sorted(flags))}">{s}</span>'
        out.append(s)
    return "".join(out)


def xhtml_page(title, lang, body, css=True):
    head = f'<link rel="stylesheet" type="text/css" href="../{CSS_PATH}"/>\n' if css else ""
    return (HDR + "<!DOCTYPE html>\n"
            f'<html {XHTML_NS} lang="{q(lang)}" xml:lang="{q(lang)}">\n'
            f'<head>\n<meta charset="utf-8"/>\n<title>{escape(title)}</title>\n{head}</head>\n'
            f"{body}\n</html>\n")


def figure_xhtml(text, n, book, caption_runs, caption_key):
    """@img path | alt text → <figure> with the image copied into OEBPS/images/."""
    path, _, alt = (x.strip() for x in text.partition("|"))
    src = (book.src_dir / path) if not Path(path).is_absolute() else Path(path)
    mt = MEDIA.get(src.suffix.lower())
    if not path or not src.is_file():
        sys.exit(f"line {n}: image not found: {path!r} (paths are relative to the text file)")
    if not mt:
        sys.exit(f"line {n}: image type not supported: {src.suffix} (use {', '.join(MEDIA)})")
    if not alt:
        book.warnings.append(f"line {n}: @img {path} has no alt text – write '@img {path} | what it shows'")
    name = f"i{len(book.images) + 1:02d}-{re.sub(r'[^A-Za-z0-9._-]', '-', src.name)}"
    book.images.append((f"images/{name}", src.read_bytes(), mt, bool(alt)))
    out = f'<figure class="img">\n<img src="../images/{q(name)}" alt="{q(alt)}"/>'
    if caption_runs is not None:
        out += f'\n<figcaption class="{ident(caption_key)}">{inline_xhtml(caption_runs)}</figcaption>'
    return out + "\n</figure>"


def story_xhtml(i, story, book, nav, report):
    """One story → (title, xhtml). Adds h1/h2 entries to nav as (level, text, href)."""
    lang = bcp47(story["opts"].get("lang", book.lang))
    typo = book.pack(story["opts"].get("lang"))
    href = f"text/s{i:02d}.xhtml"
    lines, open_list, n_head, title, entries = [], None, 0, None, []
    paras = story["paras"]
    k = 0
    while k < len(paras):
        key, text, n = paras[k]
        k += 1
        if key == tagged.IMAGE:
            caption = None
            if k < len(paras) and CAPTION_KEYS.match(paras[k][0]) and book.included(paras[k][0]):
                ckey, ctext, cn = paras[k]
                k += 1
                caption = (tagged.runs(ctext, book.cs, typo), ckey)
            if open_list:
                lines.append(f"</{open_list[0]}>")
                open_list = None
            lines.append(figure_xhtml(text, n, book, *(caption or (None, None))))
            continue
        if not book.included(key):
            report["skipped"].append(f"line {n}: @{key}")
            continue
        runs = tagged.runs(text, book.cs, typo)
        plain = "".join(t for _, t in runs)
        report["leftovers"] += [f"line {n}: {x}" for x in (typo.leftovers(plain) if typo else [])]
        tag = book.tag(key)
        lst = ("ol" if book.eff(key, "list") == "number" else "ul") if tag == "li" else None
        if open_list and (lst != open_list[0]):
            lines.append(f"</{open_list[0]}>")
            open_list = None
        if lst and not open_list:
            base = key
            while book.ps[base].get("based") and book.eff(book.ps[base]["based"], "list"):
                base = book.ps[base]["based"]           # odrk based on odr → <ul class="odr">
            lines.append(f'<{lst} class="{ident(base)}">')
            open_list = (lst, base)
        attr = f' class="{ident(key)}"'
        m = HEADING.match(key)
        if m:
            n_head += 1
            hid = f"s{i:02d}-t{n_head}"                 # t = target; numbered per story, any level
            attr += f' id="{hid}"'
            label = re.sub(r"[ \t\n\u2028]+", " ", plain).strip()      # keeps the no-break spaces
            title = title or label
            if int(m.group(1)) <= 2:
                entries.append((int(m.group(1)), label, f"{href}#{hid}"))
        lines.append(f"<{tag}{attr}>{inline_xhtml(runs)}</{tag}>")
    if open_list:
        lines.append(f"</{open_list[0]}>")
    name = re.sub(r"^\d+\s+", "", story["name"]) or story["name"]
    if not entries:                                  # every story stays reachable from the TOC
        entries = [(1, name, href)]
    nav += entries
    title = title or name
    body = f'<body>\n<section epub:type="chapter" class="story">\n' + "\n".join(lines) + "\n</section>\n</body>"
    return title, lang, xhtml_page(title, lang, body)


def nest(entries):
    """[(level, text, href)] → [(text, href, children)]: an h2 goes under the h1 before it
    in the same story file, otherwise it stays at the top level."""
    tree = []
    for level, text, href in entries:
        if level == 2 and tree and tree[-1][1].split("#")[0] == href.split("#")[0]:
            tree[-1][2].append((text, href, []))
        else:
            tree.append((text, href, []))
    return tree


def nav_xhtml(tree, lang, title, first, first_title):
    def ol(items):
        return "<ol>\n" + "\n".join(
            f'<li><a href="{q(h)}">{escape(t)}</a>' + (ol(ch) if ch else "") + "</li>" for t, h, ch in items) + "\n</ol>"
    body = (f'<body>\n<nav epub:type="toc" id="toc">\n<h1>{escape(title)}</h1>\n{ol(tree)}\n</nav>\n'
            f'<nav epub:type="landmarks" hidden="">\n<ol>\n'
            f'<li><a epub:type="toc" href="nav.xhtml">{escape(title)}</a></li>\n'
            f'<li><a epub:type="bodymatter" href="{q(first)}">{escape(first_title)}</a></li>\n</ol>\n</nav>\n</body>')
    return xhtml_page(title, lang, body, css=False)


def ncx(tree, uid, title):
    order = [0]

    def points(items):
        out = []
        for t, h, ch in items:
            order[0] += 1
            out.append(f'<navPoint id="np{order[0]}" playOrder="{order[0]}"><navLabel><text>{escape(t)}</text></navLabel>'
                       f'<content src="{q(h)}"/>{points(ch)}</navPoint>')
        return "".join(out)
    depth = 2 if any(ch for _, _, ch in tree) else 1
    return (HDR + '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">\n'
            f'<head><meta name="dtb:uid" content="{q(uid)}"/><meta name="dtb:depth" content="{depth}"/>'
            '<meta name="dtb:totalPageCount" content="0"/><meta name="dtb:maxPageNumber" content="0"/></head>\n'
            f'<docTitle><text>{escape(title)}</text></docTitle>\n<navMap>{points(tree)}</navMap>\n</ncx>\n')


def opf(meta, items, spine, langs):
    m = [f'<dc:identifier id="bookid">{escape(meta["id"])}</dc:identifier>',
         f'<dc:title>{escape(meta["title"])}</dc:title>']
    m += [f"<dc:language>{escape(lg)}</dc:language>" for lg in langs]
    if meta.get("author"):
        m.append(f'<dc:creator id="creator">{escape(meta["author"])}</dc:creator>')
    m.append(f'<meta property="dcterms:modified">{meta["modified"]}</meta>')
    for prop, values in meta["a11y"].items():
        for v in ([values] if isinstance(values, str) else values):
            m.append(f'<meta property="schema:{prop}">{escape(v)}</meta>')
    if meta.get("cover"):
        m.append('<meta name="cover" content="cover-image"/>')
    man = "\n    ".join(
        f'<item id="{i}" href="{q(h)}" media-type="{mt}"' + (f' properties="{p}"' if p else "") + "/>"
        for i, h, mt, p in items)
    sp = "\n    ".join(f'<itemref idref="{i}"/>' for i in spine)
    return (HDR + f'<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" '
            f'xml:lang="{q(langs[0])}">\n'
            '  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n    ' + "\n    ".join(m) + "\n  </metadata>\n"
            f"  <manifest>\n    {man}\n  </manifest>\n"
            f'  <spine toc="ncx">\n    {sp}\n  </spine>\n</package>\n')


def accessibility(book, cover):
    """schema.org accessibility metadata (EPUB Accessibility 1.1), computed from the content;
    any key can be replaced in styles.json "epub": {"accessibility": {...}}."""
    alts = [has for *_, has in book.images] + ([True] if cover else [])   # the cover's alt is the title
    visual = bool(alts)
    features = ["structuralNavigation", "tableOfContents", "readingOrder"]
    if visual and all(alts):
        features.append("alternativeText")
    summary = ("Text with structural headings in reading order and a table of contents. "
               + ("Every image has a text alternative. " if visual and all(alts) else
                  "Some images have no text alternative. " if visual else "")
               + "No known hazards.")
    a = {"accessMode": ["textual"] + (["visual"] if visual else []),
         "accessModeSufficient": ["textual"] if all(alts) else ["textual,visual"],
         "accessibilityFeature": features,
         "accessibilityHazard": ["none"],
         "accessibilitySummary": summary}
    over = book.epub.get("accessibility", {})
    unknown = set(over) - set(A11Y_KEYS)
    if unknown:
        sys.exit(f'"epub": "accessibility": unknown keys {", ".join(sorted(unknown))} (allowed: {", ".join(A11Y_KEYS)})')
    a.update(over)
    return a


# ---------------------------------------------------------------- build
def modified_time():
    """dcterms:modified – now, or SOURCE_DATE_EPOCH for reproducible builds."""
    t = os.environ.get("SOURCE_DATE_EPOCH")
    d = (datetime.datetime.fromtimestamp(int(t), datetime.timezone.utc) if t
         else datetime.datetime.now(datetime.timezone.utc))
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def build(text_path, cfg_path, out_path, lang=None, title=None, author=None, cover=None, book_id=None):
    cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
    book = Book(cfg, lang)
    book.src_dir = Path(text_path).resolve().parent
    stories = tagged.read(text_path, book.ps, book.aliases)
    report = {"skipped": [], "leftovers": []}
    files, items, spine, nav_entries, titles = {}, [], [], [], []
    langs = [bcp47(book.lang)]

    for i, st in enumerate(stories, 1):
        st_title, st_lang, page = story_xhtml(i, st, book, nav_entries, report)
        href = f"text/s{i:02d}.xhtml"
        files["OEBPS/" + href] = page
        items.append((f"s{i:02d}", href, "application/xhtml+xml", None))
        spine.append(f"s{i:02d}")
        titles.append((st["name"], st_lang, st_title))
        if st_lang not in langs:
            langs.append(st_lang)
    if not stories:
        sys.exit("no stories in the text (a story starts with '=== Name')")

    first_h1 = next((t for lv, t, _ in nav_entries if lv == 1), None)
    title = title or cfg.get("document", {}).get("title") or first_h1 or Path(text_path).stem
    modified = modified_time()
    uid = book_id or "urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, f"epub-publisher:{title}|{author or ''}"))
    toc_title = book.epub.get("toc_title") or TOC_TITLE.get(book.lang.split("-")[0], "Contents")
    tree = nest(nav_entries)

    if cover:
        cp = Path(cover)
        mt = MEDIA.get(cp.suffix.lower())
        if not mt:
            sys.exit(f"cover must be one of {', '.join(MEDIA)}")
        files[f"OEBPS/images/cover{cp.suffix.lower()}"] = cp.read_bytes()
        items.insert(0, ("cover-image", f"images/cover{cp.suffix.lower()}", mt, "cover-image"))
        body = (f'<body>\n<section epub:type="cover" class="cover">\n'
                f'<img src="../images/cover{cp.suffix.lower()}" alt="{q(title)}"/>\n</section>\n</body>')
        files["OEBPS/text/cover.xhtml"] = xhtml_page(title, langs[0], body)
        items.insert(1, ("cover", "text/cover.xhtml", "application/xhtml+xml", None))
        spine.insert(0, "cover")

    for k, (href, data, mt, _) in enumerate(book.images, 1):
        files["OEBPS/" + href] = data
        items.append((f"img{k:02d}", href, mt, None))
    files["OEBPS/nav.xhtml"] = nav_xhtml(tree, langs[0], toc_title, "text/s01.xhtml", titles[0][2])
    files["OEBPS/toc.ncx"] = ncx(tree, uid, title)
    files["OEBPS/" + CSS_PATH] = build_css(book)
    items = [("nav", "nav.xhtml", "application/xhtml+xml", "nav"),
             ("ncx", "toc.ncx", "application/x-dtbncx+xml", None),
             ("css", CSS_PATH, "text/css", None)] + items
    files["OEBPS/content.opf"] = opf({"id": uid, "title": title, "author": author, "modified": modified,
                                      "cover": cover, "a11y": accessibility(book, cover)}, items, spine, langs)
    files["META-INF/container.xml"] = (
        HDR + '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">\n'
        '  <rootfiles>\n    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>\n'
        "  </rootfiles>\n</container>\n")

    out_path = Path(out_path)
    stamp = (1980, 1, 1, 0, 0, 0)               # fixed zip dates: the same input gives the same bytes
    with zipfile.ZipFile(out_path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype", stamp), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        for name in ["META-INF/container.xml", "OEBPS/content.opf"] + sorted(
                n for n in files if n not in ("META-INF/container.xml", "OEBPS/content.opf")):
            data = files[name]
            z.writestr(zipfile.ZipInfo(name, stamp), data.encode("utf-8") if isinstance(data, str) else data,
                       compress_type=zipfile.ZIP_DEFLATED)

    lines = [f"Title: {title}", f"Identifier: {uid}", f"Stories: {len(stories)} (one XHTML file each)", ""]
    lines += [f"  s{i:02d}  [{lg}]  {name}  –  {t}" for i, (name, lg, t) in enumerate(titles, 1)]
    lines += ["", "Languages: " + ", ".join(
        f"{lg}{'' if book.pack(lg.lower()) else ' (no typography rules)'}" for lg in langs)]
    lines += ["", "Table of contents (as in nav.xhtml):"]
    for t, _, children in tree:
        lines += [f"  {t}"] + [f"    {c}" for c, _, _ in children]
    if book.images:
        lines += ["", f"Images: {len(book.images)}"] + [f"  {h}" for h, *_ in book.images]
    if report["skipped"]:
        lines += ["", "Left out (designer notes, printed TOC, folio – set \"epub\": true on a style to keep it):"]
        lines += [f"  {x}" for x in report["skipped"]]
    if book.warnings:
        lines += ["", "Style warnings:"] + [f"  {w}" for w in book.warnings]
    lines += ["", "Typography leftovers:"] + ([f"  {x}" for x in report["leftovers"]] or ["  none"])
    rep = out_path.with_name(out_path.stem + "_report.txt")
    rep.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\n→ {out_path}\n→ {rep}")
    return out_path


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("text")
    ap.add_argument("styles")
    ap.add_argument("-o", "--out")
    ap.add_argument("--lang", help="language code; overrides document.language in the styles file")
    ap.add_argument("--title")
    ap.add_argument("--author")
    ap.add_argument("--cover", help="cover image (.jpg .png .gif .svg .webp)")
    ap.add_argument("--id", dest="book_id", help="identifier; default: a UUID derived from title + author")
    a = ap.parse_args()
    build(a.text, a.styles, a.out or Path(a.text).with_suffix(".epub"), a.lang, a.title, a.author, a.cover, a.book_id)
