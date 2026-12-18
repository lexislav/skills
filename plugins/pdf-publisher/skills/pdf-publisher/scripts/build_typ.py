"""
Tagged text + styles.json → Typst source (.typ) for a print or screen PDF.

  job = Job(cfg, target="print", lang="cs", bleed_mm=3, marks=False, base=Path("job/"))
  src = job.typ(stories)          # stories from tagged.read
  job.fonts_needed                # {(family, weight, italic): {"line": first use, "styles": [...]}}
  job.images, job.warnings, job.story_info

The design (engine choice, mapping of every style property, limits) is in
references/design.md. Text is always written as Typst string literals (typ_str), never as
markup, so no character of the source can be read as Typst syntax.
"""
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import images as IM  # noqa: E402
import tagged  # noqa: E402
import typography  # noqa: E402

MM = 72 / 25.4
LSEP, TAB, ZWSP = " ", "\t", "​"
PAGE_MARK = ""                    # page number placeholder in the folio template
WEIGHTS = [("hairline", 100), ("thin", 100), ("extralight", 200), ("ultralight", 200), ("light", 300),
           ("book", 400), ("regular", 400), ("normal", 400), ("roman", 400), ("medium", 500),
           ("semibold", 600), ("demibold", 600), ("extrabold", 800), ("ultrabold", 800),
           ("heavy", 800), ("bold", 700), ("black", 900)]
EMAIL = re.compile(r"[\w.\-]+@[\w\-]+(?:\.[\w\-]+)+")
URLISH = re.compile(r"(?:https?://|www\.)\S+")
HEADING = re.compile(r"^h([1-6])$")
MARK_LEN, MARK_GAP, MARK_W = 5 * MM, 0, 0.25    # crop marks: length, extra gap, line width (pt)


# ---------------------------------------------------------------- small helpers
def typ_str(s):
    """A Typst string literal for any text. Inside "…" only backslash, quote and control
    characters are special, so markup characters (# * _ $ @ < [ ] ` = - + / ~ //) stay literal."""
    out = ['"']
    for ch in s:
        o = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\r":
            out.append("\\r")
        elif o < 32 or o == 127 or ch in (LSEP, " "):
            out.append("\\u{%x}" % o)
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def pt(v):
    s = f"{float(v):.3f}".rstrip("0").rstrip(".")
    return (s if s not in ("", "-0") else "0") + "pt"


def weight_of(style_name):
    """InDesign font style name → (weight, italic). "Bold Italic" → (700, True)."""
    s = (style_name or "Regular").lower().replace("-", "").replace(" ", "")
    italic = "italic" in s or "oblique" in s
    s = s.replace("italic", "").replace("oblique", "")
    for word, w in WEIGHTS:
        if word in s:
            if word == "bold" and ("semi" in s or "demi" in s or "extra" in s or "ultra" in s):
                continue
            return w, italic
    return 400, italic


def cmyk_to_rgb(c, m, y, k):
    """Naive conversion for the screen target (documented in design.md, section 6)."""
    return tuple(round(255 * (1 - v / 100) * (1 - k / 100)) for v in (c, m, y))


def tab_cells(stops, n_segments, width):
    """Emulate tab stops: returns [(left, right, [(kind, idx)])] with kind "seg" or "fill".
    A left stop starts a new cell at its position; a right stop ends the current cell there
    with its segment pushed right. Stops beyond width are clamped."""
    cells, start, parts = [], 0.0, [("seg", 0)]
    for i in range(1, n_segments):
        if i - 1 < len(stops):
            al, p = stops[i - 1]
            p = max(start, min(float(p), width))
        else:
            parts += [("space", None), ("seg", i)]
            continue
        if al.startswith("Right"):
            parts += [("fill", None), ("seg", i)]
            cells.append((start, p, parts))
            start, parts = p, []
        else:                                   # Left, Center, Align-to-character → left
            cells.append((start, p, parts))
            start, parts = p, [("seg", i)]
    cells.append((start, max(start, width), parts))
    return [c for c in cells if c[1] - c[0] > 0.01 or c[2]]


# ---------------------------------------------------------------- the job
class Job:
    def __init__(self, cfg, target="print", lang=None, bleed_mm=None, marks=False, base=None,
                 title=None, author=None, font_map=None, image_dir=None):
        if target not in ("print", "screen"):
            raise ValueError("target must be print or screen")
        self.cfg, self.target, self.base = cfg, target, Path(base or ".")
        d = cfg["document"]
        self.pdf = cfg.get("pdf", {})
        self.W, self.H = d["width_mm"] * MM, d["height_mm"] * MM
        m = d.get("margins_mm", {})
        self.mt, self.mb = m.get("top", 15) * MM, m.get("bottom", 15) * MM
        self.mi, self.mo = m.get("inside", 15) * MM, m.get("outside", 15) * MM
        self.cols = int(d.get("columns", 1))
        self.gut = d.get("gutter_mm", 5) * MM
        self.tw = self.W - self.mi - self.mo
        self.bleed = (d.get("bleed_mm", 3) if bleed_mm is None else bleed_mm) * MM if target == "print" else 0
        self.marks = bool(marks) and target == "print"
        # page extension beyond the trim: the bleed, or with marks the slug that holds them
        self.ext = (max(self.bleed, 3 * MM) + MARK_LEN + 1 * MM) if self.marks else self.bleed
        self.lang = (lang or d.get("language", "en")).lower()
        self.ps = dict(cfg["paragraph_styles"])
        self.ps.setdefault("img", {"name": "Image"})   # so eff("img", "span") works without an img style
        self.aliases = cfg.get("aliases", {})
        self.cs = dict(cfg.get("character_styles", {}))
        self.cs.setdefault("nb", {"name": "No break", "nobreak": True})
        self.cs.setdefault("url", {"name": "Web address", "no_language": True})
        self.colors = cfg.get("colors", {})
        self.font_map = dict(self.pdf.get("font_map", {}))
        self.font_map.update(font_map or {})
        self.typo_opts = cfg.get("typography", {})
        self.title, self.author = title or self.pdf.get("title"), author or self.pdf.get("author")
        self.image_dir = image_dir
        self._packs = {}
        self.fonts_needed = {}          # (family, weight, italic) -> {"line", "styles"}
        self.warnings, self.images, self.story_info = [], [], []
        self.notes_to_designer = 0
        self.left_out = []
        self._heading_level = 0
        self.heading_keys = set()
        self.leftovers = []
        self.pad = {}                   # story index -> extra empty pages (later passes)
        self.extra = {}                 # balanced run id -> extra lines of height (later passes)
        self.runs = []

    # ---- language / typography
    def pack(self, lang):
        lang = (lang or self.lang).lower()
        if lang not in self._packs:
            opts = {k: v for k, v in self.typo_opts.items() if not isinstance(v, dict)}
            opts.update(self.typo_opts.get(lang, {}))
            pk = typography.load(lang, opts)
            self._packs[lang] = pk if pk.active else None
            if not pk.active:
                self.warnings.append(f"no typography rules for '{lang}' – hyphenation language only")
        return self._packs[lang]

    @staticmethod
    def lang_args(code):
        base, _, region = code.partition("-")
        return f'lang: "{base}"' + (f', region: "{region}"' if region else "")

    # ---- style lookups
    def eff(self, key, prop, default=None):
        return tagged.effective(self.ps, key, prop, default)

    def color(self, name):
        if name in ("Black", None):
            return "cmyk(0%, 0%, 0%, 100%)" if self.target == "print" else "rgb(0, 0, 0)"
        if name == "Paper":
            return "cmyk(0%, 0%, 0%, 0%)" if self.target == "print" else "rgb(255, 255, 255)"
        if name == "Registration":
            return "cmyk(100%, 100%, 100%, 100%)"
        if name not in self.colors:
            sys.exit(f"unknown colour {name!r}; defined: {', '.join(self.colors)}")
        c, m, y, k = self.colors[name]
        if self.target == "print":
            return f"cmyk({c}%, {m}%, {y}%, {k}%)"
        override = self.pdf.get("rgb", {}).get(name)
        if override:
            return f'rgb("{override}")'
        return "rgb(%d, %d, %d)" % cmyk_to_rgb(c, m, y, k)

    def family(self, fam):
        return self.font_map.get(fam, fam)

    def need_font(self, family, style_name, where, style_label):
        """Record a font variant and which style asks for it (named in a missing-font error)."""
        w, it = weight_of(style_name)
        rec = self.fonts_needed.setdefault((self.family(family), w, it), {"line": where, "styles": []})
        if style_label not in rec["styles"]:
            rec["styles"].append(style_label)

    # ---- paragraph style → Typst functions
    def text_args(self, key, size_only=False):
        e = self.eff
        size, lead = e(key, "size", 10), e(key, "lead", None)
        lead = lead if lead is not None else size * 1.2
        w, it = weight_of(e(key, "style", "Regular"))
        args = [f"font: {typ_str(self.family(e(key, 'font', 'Libertinus Serif')))}", f"size: {pt(size)}",
                f"weight: {w}", f'style: "{"italic" if it else "normal"}"',
                f"top-edge: {pt(lead)}", 'bottom-edge: "baseline"', f"fill: {self.color(e(key, 'color'))}"]
        if e(key, "track"):
            args.append(f"tracking: {e(key, 'track') / 1000:.4f}em")
        args.append(f"hyphenate: {'true' if e(key, 'hyph', True) else 'false'}")
        _, runts, warn = tagged.wrap(self.ps, key) if key != "_base" else (False, False, None)
        if warn and warn not in self.warnings:
            self.warnings.append(warn)
        costs = ["hyphenation: 150%"]
        if runts:
            costs.append("runt: 500%")
        args.append(f"costs: ({', '.join(costs)})")
        return args

    def align_of(self, key):
        just = self.eff(key, "just", "LeftAlign")
        justify = "Justified" in just
        if just == "FullyJustified":
            w = f"@{key}: FullyJustified (last line justified too) is set as LeftJustified in the PDF"
            if w not in self.warnings:
                self.warnings.append(w)
        side = "right" if just.startswith("Right") else "center" if just.startswith("Center") else "left"
        return justify, side

    def style_defs(self, used):
        out = []
        for key in sorted(used):
            justify, side = self.align_of(key)
            fi = self.eff(key, "fi", 0) or 0
            li, ri = self.eff(key, "li", 0) or 0, self.eff(key, "ri", 0) or 0
            is_list = bool(self.eff(key, "list"))
            balance = tagged.wrap(self.ps, key)[0] if key != "_base" else False
            body = "body"
            if self.eff(key, "caps"):
                body = "upper(body)"
            if balance:
                body = f"pp-balance({side}, {body})"
            par = [f"justify: {'true' if justify else 'false'}"]
            if fi > 0 and not is_list:
                par.append(f"first-line-indent: (amount: {pt(fi)}, all: true)")
            blk = ["width: 100%", "above: 0pt", "below: 0pt"]
            if self.eff(key, "keepnext", 0) or HEADING.match(key):
                blk.append("sticky: true")
            if self.eff(key, "keepall"):
                blk.append("breakable: false")
            padl = 0 if is_list else li
            inner = (f"{{ set text({', '.join(self.text_args(key))}); set par({', '.join(par)}); "
                     f"set align({side}); {body} }}")
            if padl or ri:
                inner = f"pad(left: {pt(padl)}, right: {pt(ri)}, {inner})"
            out.append(f"// @{key} – {self.ps[key].get('name', key)}")
            out.append(f"#let pt-{key}(body) = {{ set text({', '.join(self.text_args(key))}); body }}")
            out.append(f"#let ps-{key}(body) = block({', '.join(blk)}, {inner})")
        return "\n".join(out)

    # ---- inline content
    def char_wrap(self, keys, expr, para_key, line):
        """Apply character styles (a set of keys) to a Typst expression."""
        fam = self.eff(para_key, "font", "Libertinus Serif")
        style = self.eff(para_key, "style", "Regular")
        owner = f"paragraph style @{para_key}"
        args, wrappers = [], []
        for k in sorted(keys):
            c = self.cs.get(k, {})
            if "font" in c:
                fam = c["font"]
                owner = f"character style {{{k}:}} in @{para_key}"
                args.append(f"font: {typ_str(self.family(fam))}")
            if "style" in c:
                style = c["style"]
                owner = f"character style {{{k}:}} in @{para_key}"
                w, it = weight_of(style)
                args += [f"weight: {w}", f'style: "{"italic" if it else "normal"}"']
            if "color" in c:
                args.append(f"fill: {self.color(c['color'])}")
            if "size" in c:
                args.append(f"size: {pt(c['size'])}")
            if c.get("no_language") or k == "url":
                args.append("hyphenate: false")
            pos = c.get("position")
            if pos in ("OTSuperscript", "Superscript"):
                wrappers.append(f"super.with(typographic: {'true' if pos == 'OTSuperscript' else 'false'})")
            elif pos in ("OTSubscript", "Subscript"):
                wrappers.append("sub")
            caps = c.get("caps")
            if caps in ("AllCaps", True):
                wrappers.append("upper")
            elif caps in ("SmallCaps", "CapToSmallCap"):
                wrappers.append("smallcaps")
            if c.get("nobreak") or k == "nb":
                wrappers.append("box")
        self.need_font(fam, style, f"line {line}", owner)
        if args:
            expr = f"text({', '.join(args)}, {expr})"
        for w in wrappers:
            expr = f"{w}({expr})"
        return expr

    def link_target(self, text):
        t = text.replace(ZWSP, "").strip(" .,;:")
        if EMAIL.fullmatch(t):
            return "mailto:" + t
        if URLISH.match(t):
            return t if t.startswith("http") else "https://" + t
        return None

    def inline(self, text, para_key, typo, line):
        """Paragraph text → list of segments split at tabs; each segment a Typst content expr."""
        runs = tagged.runs(text, self.cs, typo)
        if typo:
            plain = "".join(t for _, t in runs)
            self.leftovers += [f"line {line}: {x}" for x in typo.leftovers(plain)]
        segs, cur = [], []
        for flags, t in runs:
            keys = set(flags)
            pieces = re.split(f"([{LSEP}{TAB}])", t)
            for piece in pieces:
                if piece == TAB:
                    segs.append(cur)
                    cur = []
                    continue
                if piece == LSEP:
                    cur.append("linebreak()")
                    continue
                if not piece:
                    continue
                if "url" in keys:
                    # a long URL wraps only after a single "/": unbreakable boxes joined by
                    # zero-width spaces (Typst would otherwise also break after "." and "-")
                    parts = [x for x in re.split(r"(?<=[^/:]/)(?!/)", piece) if x]
                    expr = "{" + '; "\\u{200b}"; '.join(f"box({typ_str(x)})" for x in parts) + "}"
                else:
                    expr = typ_str(piece)
                expr = self.char_wrap(keys, expr, para_key, line)
                if self.target == "screen" and ("url" in keys or "nb" in keys):
                    href = self.link_target(piece)
                    if href:
                        expr = f"link({typ_str(href)}, {expr})"
                cur.append(expr)
        if not runs:
            self.need_font(self.eff(para_key, "font", "Libertinus Serif"), self.eff(para_key, "style", "Regular"),
                           f"line {line}", f"paragraph style @{para_key}")
        segs.append(cur)
        return ["{" + "; ".join(s) + "}" if s else "[]" for s in segs]

    def cells(self, key, segs):
        """Tab emulation: segments → a grid row (see tab_cells)."""
        stops = [(al, self.expr(pos)) for al, pos in self.eff(key, "tabs", [])]
        li = self.eff(key, "li", 0) or 0
        width = self.tw - li - (self.eff(key, "ri", 0) or 0)
        if not stops:
            return "{" + "; h(1em); ".join(segs) + "}"
        stops = [(al, p - li) for al, p in stops]
        cols, content = [], []
        for left, right, parts in tab_cells(stops, len(segs), width):
            cols.append(pt(right - left))
            bits = []
            for kind, i in parts:
                if kind == "seg":
                    bits.append(segs[i])
                elif kind == "fill":
                    bits.append("h(1fr)")
                else:
                    bits.append("h(1em)")
            if len(parts) == 3 and parts[0][0] == "seg" and parts[1][0] == "fill" and segs[parts[0][1]] == "[]":
                bits = [f"align(right, {segs[parts[2][1]]})"]
            content.append("{" + "; ".join(bits) + "}" if bits else "[]")
        return f"grid(columns: ({', '.join(cols)},), column-gutter: 0pt, {', '.join(content)})"

    def expr(self, v):
        if isinstance(v, (int, float)):
            return v
        return eval(v, {"__builtins__": {}}, {"text_width": self.tw, "col_width": self.colw(self.cols), "mm": MM})

    def colw(self, n):
        return (self.tw - (n - 1) * self.gut) / n

    # ---- paragraphs
    def para(self, key, text, typo, line, story):
        if key == "img":
            return self.image_para(text, line, story)
        if key.startswith("pokyn"):
            self.notes_to_designer += 1          # kept on purpose ("pdf": true)
        segs = self.inline(text, key, typo, line)
        if self.eff(key, "lead_tab"):
            segs.insert(0, "[]")
        body = segs[0] if len(segs) == 1 else self.cells(key, segs)
        m = HEADING.match(key)
        if m:
            # a real heading (bookmark, TOC entry, H tag). The style key travels in
            # `supplement`; the show rule applies ps-<key> *inside* the heading, so the
            # paragraph style wins over Typst's own heading look, and the body stays plain
            # for the TOC. The semantic level never skips (PDF/UA).
            level = min(int(m.group(1)), self._heading_level + 1)
            self._heading_level = level
            self.heading_keys.add(key)
            outlined = "false" if story.get("_no_toc") else "true"
            return f'heading(level: {level}, outlined: {outlined}, bookmarked: true, supplement: [{key}], {body})'
        return f"ps-{key}({body})"

    def image_para(self, text, line, story):
        path, _, alt = text.partition("|")
        src = (self.base / path.strip()).resolve()
        alt = alt.strip()
        if not src.exists():
            sys.exit(f"line {line}: image not found: {src}")
        im = IM.info(src)
        span = bool(self.eff("img", "span"))
        n = 1 if span else story["cols"]
        width = self.tw if span else self.colw(n)
        rec = {"line": line, "file": str(src), **im, "placed_w_mm": round(width / MM, 1)}
        rec["ppi"] = round(IM.ppi(im, width))
        src = self.prepare_image(src, im, width, rec)
        if not alt:
            self.warnings.append(f"line {line}: image without alt text ({Path(path).name}); "
                                 "write @img FILE | description (required for PDF/UA)")
        self.images.append(rec)
        return (f"block(width: 100%, above: 0pt, below: 0pt, image({typ_str(str(src))}, width: 100%"
                + (f", alt: {typ_str(alt)}" if alt else "") + "))")

    def prepare_image(self, src, im, width_pt, rec):
        if self.target == "print":
            if im["space"] != "CMYK":
                rec["warn"] = f"{im['space']} image in a print PDF – convert to CMYK for the printer's profile"
            if rec["ppi"] < 300:
                rec["warn"] = (rec.get("warn", "") + "; " if rec.get("warn") else "") + f"only {rec['ppi']} ppi at placed size (300 needed)"
            return src
        if rec["ppi"] < 100:
            rec["warn"] = f"only {rec['ppi']} ppi at placed size – soft on screen"
        target_px = width_pt / 72 * 150
        if im["width"] > target_px * 1.1 or im["space"] == "CMYK":
            if self.image_dir is None:
                rec["note"] = "not downsampled (no image folder)"
                return src
            new = IM.downsample(src, self.image_dir, min(im["width"], target_px), to_srgb=im["space"] == "CMYK")
            if new:
                rec["note"] = f"downsampled to {int(min(im['width'], target_px))} px wide (150 ppi)"
                return new
            rec["note"] = "not downsampled: sips not available"
        return src

    # ---- stories
    def story_blocks(self, st, story_index):
        """Paragraphs → [(kind, code, key_first, key_last)] with lists grouped."""
        typo = self.pack(st["opts"].get("lang"))
        items = []
        paras = st["paras"]
        i = 0
        while i < len(paras):
            key, text, line = paras[i]
            if not self.in_pdf(key):
                self.left_out.append(f"line {line}: @{key} {text[:50]}")
                i += 1
                continue
            lt = self.eff(key, "list") if key != "img" else None
            if lt:
                group = []
                while (i < len(paras) and self.eff(paras[i][0], "list") == lt and paras[i][0] != "img"
                       and self.in_pdf(paras[i][0])):
                    group.append(paras[i])
                    i += 1
                items.append(("list", self.list_code(lt, group, typo, st), group[0][0], group[-1][0]))
                continue
            items.append(("para", self.para(key, text, typo, line, st), key, key))
            i += 1
        return items

    def in_pdf(self, key):
        """Designer notes (pokyn…) stay out of the PDF unless their style says "pdf": true;
        any style can be left out with "pdf": false (the same rule as epub-publisher)."""
        flag = self.ps.get(key, {}).get("pdf")
        if flag is not None:
            return bool(flag)
        return not key.startswith("pokyn")

    def list_code(self, kind, group, typo, st):
        k0 = group[0][0]
        fi = self.eff(k0, "fi", 0) or 0
        li = self.eff(k0, "li", 0) or 0
        mw = max(-fi, 0) or 12
        indent = max(li + fi, 0) if fi < 0 else li
        gap = (self.eff(k0, "sa", 0) or 0) + (self.eff(group[1][0], "sb", 0) or 0) if len(group) > 1 else 0
        items = ", ".join(self.para(k, t, typo, n, st) for k, t, n in group)
        if kind == "number":
            numbering = f'n => box(width: {pt(mw)}, align(left, pt-{k0}(str(n) + ".")))'
            return (f"enum(numbering: {numbering}, indent: {pt(indent)}, body-indent: 0pt, "
                    f"spacing: {pt(gap)}, tight: true, {items})")
        bullet = self.eff(k0, "bullet", "•")
        return (f"list(marker: box(width: {pt(mw)}, align(left, pt-{k0}({typ_str(bullet)}))), indent: {pt(indent)}, "
                f"body-indent: 0pt, spacing: {pt(gap)}, tight: true, {items})")

    def gap(self, prev_key, next_key):
        return (self.eff(prev_key, "sa", 0) or 0) + (self.eff(next_key, "sb", 0) or 0)

    def story_body(self, st, idx):
        items = self.story_blocks(st, idx)
        n = st["cols"]
        # segments: runs of column text, spanning paragraphs, page/column starts
        segs = []
        for it in items:
            kind, code, k0, k1 = it
            start = self.eff(k0, "start", "Anywhere") if kind == "para" else "Anywhere"
            spans = n > 1 and kind == "para" and bool(self.eff(k0, "span"))
            if start in ("NextPage", "NextOddPage", "NextFrame") and segs:
                segs.append(("break", "pagebreak(weak: true" + (', to: "odd"' if start == "NextOddPage" else "") + ")", None, None))
            if spans:
                segs.append(("span", [it], k0, k1))
            elif segs and segs[-1][0] == "run":
                segs[-1][1].append(it)
                segs[-1] = ("run", segs[-1][1], segs[-1][2], k1)
            else:
                segs.append(("run", [it], k0, k1))
            if start == "NextColumn" and kind == "para" and len(segs[-1][1]) > 1:
                pass                     # handled inline below
        out, prev_key = [], None
        for si, (kind, its, k0, k1) in enumerate(segs):
            if kind == "break":
                out.append("#" + its)
                prev_key = None
                continue
            if prev_key is not None:
                out.append(f"#v({pt(self.gap(prev_key, k0))}, weak: true)")
            lines = []
            pk = None
            for (_, code, a, b) in its:
                if pk is not None:
                    lines.append(f"v({pt(self.gap(pk, a))}, weak: true)")
                if self.eff(a, "start") == "NextColumn" and pk is not None:
                    lines.append("colbreak(weak: true)")
                lines.append(code)
                pk = b
            body = "{\n  " + "\n  ".join(lines) + "\n}"
            if kind == "run" and n > 1:
                nxt = segs[si + 1][0] if si + 1 < len(segs) else None
                lead = self.eff("_base", "lead", 12)
                if nxt == "span" or (nxt is None and self.pdf.get("balance_last_page", True)):
                    rid = f"{idx + 1}.{si + 1}"
                    self.runs.append(rid)
                    out.append(f"#pp-balanced({n}, {pt(self.gut)}, {pt(lead)}, {self.extra.get(rid, 0)}, "
                               f"{typ_str(rid)}, {body})")
                else:
                    out.append(f"#columns({n}, gutter: {pt(self.gut)}, {body})")
            else:
                out.append("#" + body)
            prev_key = k1
        return "\n".join(out)

    def story(self, st, idx):
        o = st["opts"]
        st["cols"] = int(o.get("cols", self.cols))
        st["_no_toc"] = o.get("master") == "none" or "toc" in o
        lang = (o.get("lang") or self.lang).lower()
        folio = o.get("master") != "none" and bool(self.cfg.get("folio"))
        bg = []
        if o.get("bg"):
            bg.append(f"pp-bg-color({self.color(o['bg'])})")
        if o.get("bgimage"):
            p = (self.base / o["bgimage"]).resolve()
            if not p.exists():
                sys.exit(f"story {st['name']!r}: bgimage not found: {p}")
            im = IM.info(p)
            w, h = self.W + 2 * self.bleed, self.H + 2 * self.bleed
            rec = {"line": f"story {st['name']}", "file": str(p), **im, "placed_w_mm": round(w / MM, 1)}
            rec["ppi"] = round(IM.ppi(im, w, h))
            p = self.prepare_image(p, im, w, rec)
            self.images.append(rec)
            bg.append(f"pp-bg-image({typ_str(str(p))})")
        lines = [f"// ===== story {idx + 1}: {st['name']}",
                 "#pagebreak(weak: true)" if idx else "",
                 f"#set page(foreground: pp-foreground({'true' if folio else 'false'}), "
                 f"background: {('{' + '; '.join(bg) + '}') if bg else 'none'})",
                 f"#set text({self.lang_args(lang)})",
                 f"#context [#metadata((story: {idx + 1}, page: here().page())) <pp-story>]"]
        body = self.story_body(st, idx)
        if "toc" in o:
            depth = int(o["toc"]) if str(o["toc"]).isdigit() else 2
            body += f"\n#v({pt(self.eff('_base', 'lead', 12))}, weak: true)\n#outline(title: none, depth: {depth})"
        fr, va = o.get("frame"), o.get("valign")
        if fr or va:
            where, _, h = (fr or "full").partition(":")
            height = pt(float(h) * MM) if h else "100%"
            al = {"bottom": "bottom", "center": "horizon"}.get(va, "top")
            inner = f"block(width: 100%, height: {height}, align({al}, [\n{body}\n]))"
            if where == "bottom":
                inner = f"block(width: 100%, height: 100%, align(bottom, {inner}))"
            body = "#" + inner
        lines.append(body)
        # an empty page needs some content, or Typst drops it before the next page set rule
        lines += ["#pagebreak()\n#box()"] * self.pad.get(idx, 0)
        return "\n".join(x for x in lines if x != "")

    # ---- page furniture
    def furniture(self):
        W, H, ext, b = self.W, self.H, self.ext, self.bleed
        f = self.cfg.get("folio") or {}
        out = []
        # folio content
        if f:
            key = f.get("style", "folio")
            if key not in self.ps:
                sys.exit(f"folio style {key!r} is not a paragraph style")
            tmpl = f.get("template", "#").replace("#", PAGE_MARK)
            runs = tagged.runs(tmpl, self.cs, self.pack(None))
            parts = []
            for flags, t in runs:
                for piece in re.split(f"({PAGE_MARK})", t):
                    if piece == PAGE_MARK:
                        parts.append("counter(page).display()")
                    elif piece:
                        parts.append(self.char_wrap(set(flags), typ_str(piece), key, "folio"))
            out.append(f"#let pp-folio-text() = {{ {'; '.join(parts)} }}")
            off = f.get("offset_mm", 8) * MM
            L, T = 120, 14
            placement = f.get("placement", "outer-vertical")
            screen = self.target == "screen"
            if placement == "outer-vertical":
                xr, xl = W - off - T, off
                out.append(
                    "#let pp-folio(recto) = place(top + left, dx: "
                    f"{pt(ext)} + (if recto {{ {pt(xr)} }} else {{ {pt(xl)} }}), dy: {pt(ext + H / 2 - L / 2)}, "
                    f"rotate(-90deg, reflow: true, box(width: {pt(L)}, height: {pt(T)}, "
                    f"align(center + horizon, pt-{key}(pp-folio-text())))))")
            else:
                y = H - off - T
                out.append(
                    "#let pp-folio(recto) = place(top + left, dx: "
                    f"{pt(ext)} + (if recto {{ {pt(W - self.mo - L)} }} else {{ {pt(self.mo)} }}), dy: {pt(ext + y)}, "
                    f"box(width: {pt(L)}, height: {pt(T)}, align((if recto {{ right }} else {{ left }}) + horizon, "
                    f"pt-{key}(pp-folio-text()))))")
            recto = "true" if screen else "calc.odd(here().page())"
        else:
            out.append("#let pp-folio(recto) = none")
            recto = "true"
        # crop marks
        if self.marks:
            d0 = max(b, 3 * MM)            # marks start outside the bleed
            segs = []
            for cx, sx in ((0, -1), (W, 1)):
                for cy, sy in ((0, -1), (H, 1)):
                    x, y = ext + cx, ext + cy
                    # horizontal mark at the trim line y, vertical at the trim line x
                    segs.append(f"place(top + left, line(start: ({pt(x + sx * d0)}, {pt(y)}), "
                                f"end: ({pt(x + sx * (d0 + MARK_LEN))}, {pt(y)}), stroke: pp-reg))")
                    segs.append(f"place(top + left, line(start: ({pt(x)}, {pt(y + sy * d0)}), "
                                f"end: ({pt(x)}, {pt(y + sy * (d0 + MARK_LEN))}), stroke: pp-reg))")
            out.append(f"#let pp-reg = {pt(MARK_W)} + cmyk(100%, 100%, 100%, 100%)")
            out.append("#let pp-marks = pdf.artifact({ " + "; ".join(segs) + " })")
        else:
            out.append("#let pp-marks = none")
        out.append(f"#let pp-foreground(folio) = context {{ pp-marks; if folio {{ pp-folio({recto}) }} }}")
        # backgrounds reach the bleed edge, never the slug
        o = ext - b
        out.append(f"#let pp-bg-color(c) = place(top + left, dx: {pt(o)}, dy: {pt(o)}, "
                   f"rect(width: {pt(W + 2 * b)}, height: {pt(H + 2 * b)}, fill: c, stroke: none))")
        out.append(f"#let pp-bg-image(p) = place(top + left, dx: {pt(o)}, dy: {pt(o)}, pdf.artifact("
                   f"image(p, width: {pt(W + 2 * b)}, height: {pt(H + 2 * b)}, fit: \"cover\")))")
        return "\n".join(out)

    # ---- document
    def typ(self, stories):
        used = {"_base"}
        for st in stories:
            used |= {k for k, _, _ in st["paras"]}
        if self.cfg.get("folio"):
            used.add(self.cfg["folio"].get("style", "folio"))
        if any("toc" in st["opts"] for st in stories):
            used |= {k for k in ("toc1", "toc2", "toc3") if k in self.ps}
        used = {k for k in used if k in self.ps}
        self._heading_level = 0
        body = [self.story(st, i) for i, st in enumerate(stories)]
        title = self.title or self.cfg["document"].get("title") or next((t for st in stories for k, t, _ in st["paras"] if HEADING.match(k)), "Document")
        title = re.sub(r"\{[\w+-]+:|\}|<br>|<tab>", " ", title).strip()
        title = re.sub(r"\s+", " ", title)
        base_lead = self.eff("_base", "lead", 12)
        base_size = self.eff("_base", "size", 10)
        top = max(self.mt - (base_lead - 0.8 * base_size), 0)
        doc_args = [f"title: {typ_str(title)}"]
        if self.author:
            doc_args.append(f"author: {typ_str(self.author)}")
        if self.pdf.get("keywords"):
            doc_args.append(f"keywords: {typ_str(self.pdf['keywords'])}")
        if self.target == "screen":
            margin = f"(left: {pt(self.mi)}, right: {pt(self.mo)}, top: {pt(top)}, bottom: {pt(self.mb)})"
        else:
            margin = f"(inside: {pt(self.mi)}, outside: {pt(self.mo)}, top: {pt(top)}, bottom: {pt(self.mb)})"
        page = [f"width: {pt(self.W)}", f"height: {pt(self.H)}", f"margin: {margin}", "binding: left"]
        if self.ext:
            page.append(f"bleed: {pt(self.ext)}")
        toc_rules = self.toc_rules()
        hs = ", ".join(f'"{k}": ps-{k}' for k in sorted(self.heading_keys)) or ":"
        toc_rules += f"\n#let pp-headings = ({hs},)" if self.heading_keys else "\n#let pp-headings = (:)"
        toc_rules += "\n#show heading: it => pp-headings.at(it.supplement.text)(it.body)"
        head = [
            "// Generated by pdf-publisher (build_typ.py). Do not edit: change text.txt or styles.json and rebuild.",
            f"// target: {self.target}; trim {self.W / MM:.1f} × {self.H / MM:.1f} mm; "
            f"bleed {self.bleed / MM:.1f} mm; page extension {self.ext / MM:.1f} mm",
            f"#set document({', '.join(doc_args)})",
            f"#set page({', '.join(page)})",
            f"#set text({self.lang_args(self.lang)}, {', '.join(self.text_args('_base'))})",
            "#set par(leading: 0pt, spacing: 0pt, linebreaks: \"optimized\", "
            "justification-limits: (spacing: (min: 80%, max: 133%), tracking: (min: -0.01em, max: 0.01em)))",
            "#set block(spacing: 0pt)",
            "#set smartquote(enabled: false)",
            "#set list(spacing: 0pt)",
            "#set enum(spacing: 0pt)",
            HELPERS,
            self.style_defs(used),
            self.furniture(),
            toc_rules,
        ]
        end = "#context [#metadata((story: 0, page: here().page())) <pp-story>]"
        return "\n".join(head + body + [end]) + "\n"

    def toc_rules(self):
        rules = []
        for level in (1, 2, 3):
            key = next((k for k in (f"toc{level}", f"toc{level - 1}", "toc1", "text") if k in self.ps), "_base")
            stops = [(al, self.expr(pos)) for al, pos in self.eff(key, "tabs", [])]
            lead_tab = bool(self.eff(key, "lead_tab")) and len(stops) >= 2
            segs = (["[]"] if lead_tab else []) + ["it.body()", "it.page()"]
            row = self.cells(key, segs) if stops else "{it.body(); h(1fr); it.page()}"
            rules.append(f"#show outline.entry.where(level: {level}): it => "
                         f"link(it.element.location(), ps-{key}({row}))")
            self.need_font(self.eff(key, "font", "Libertinus Serif"), self.eff(key, "style", "Regular"),
                           "TOC", f"paragraph style @{key} (TOC)")
        rules.append("#show outline.entry: it => { v(0pt); it }")
        return "\n".join(rules)


HELPERS = r"""
// Balanced lines: narrowest width that keeps the line count (like CSS text-wrap: balance).
#let pp-balance(side, body) = layout(size => {
  let full = measure(block(width: size.width, body)).height
  let lo = size.width / 3
  let hi = size.width
  for _ in range(10) {
    let mid = (lo + hi) / 2
    if measure(block(width: mid, body)).height > full { lo = mid } else { hi = mid }
  }
  align(side, block(width: calc.min(hi + 0.5pt, size.width), body))
})
// Balanced columns (Typst columns do not balance by themselves). The height is the text
// height / n, rounded up to whole lines, plus `extra` lines; the build script raises `extra`
// for a run whose end marker (pp-run-in) lands below the block (pp-run-out).
#let pp-balanced(n, gutter, lead, extra, id, body) = layout(size => context {
  let colw = (size.width - gutter * (n - 1)) / n
  let h = measure(block(width: colw, body)).height
  let page-h = page.height - page.margin.top - page.margin.bottom
  let pos = here().position().y - page.margin.top
  let rem = calc.max(page-h - pos, 0pt)
  let per = calc.ceil(h / n / lead - 0.01) * lead + extra * lead
  let height = if per <= rem { per } else {
    let rest = h - n * rem
    let full = calc.floor(rest / (n * page-h))
    let last = rest - full * n * page-h
    rem + full * page-h + calc.ceil(last / n / lead - 0.01) * lead + extra * lead
  }
  block(width: 100%, height: height, columns(n, gutter: gutter, { body; [#metadata(id)<pp-run-in>] }))
  [#metadata(id)<pp-run-out>]
})
""".strip("\n")
