"""Typst source generation: escaping, style mapping, page geometry. No Typst needed."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))
import build_typ as B  # noqa: E402
import tagged  # noqa: E402

PRESETS = ["a4-report", "annual-report-215-square"]
SOURCES = ["examples/sample-report/text.txt", "examples/bilingual/text.txt", "tests/fixtures/showcase/text.txt"]
SPECIAL = 'a#b*c_d$e@f<g>h[i]j`k=l-m+n/o//p~q\'r"s\\t {x} https://x.cz/a_b -- ...    end'


def unquote(lit):
    """Parse a Typst string literal the way Typst does (the subset typ_str emits)."""
    assert lit[0] == lit[-1] == '"'
    out, i, s = [], 1, lit
    while i < len(s) - 1:
        c = s[i]
        if c == "\\":
            n = s[i + 1]
            if n == "u":
                j = s.index("}", i)
                out.append(chr(int(s[i + 3:j], 16)))
                i = j + 1
                continue
            out.append({"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"'}[n])
            i += 2
            continue
        assert c != '"', "unescaped quote"
        out.append(c)
        i += 1
    return "".join(out)


def load(src, preset):
    cfg = json.loads((SKILL / "presets" / preset / "styles.json").read_text(encoding="utf-8"))
    ps = dict(cfg["paragraph_styles"], img={"name": "Image"})
    return cfg, tagged.read(SKILL / src, ps, cfg.get("aliases", {}))


def generate(src, preset, target, **kw):
    cfg, stories = load(src, preset)
    job = B.Job(cfg, target=target, lang="cs", base=(SKILL / src).parent, **kw)
    return job, job.typ([dict(s) for s in stories])


class Escaping(unittest.TestCase):
    def test_round_trip(self):
        lit = B.typ_str(SPECIAL)
        self.assertEqual(unquote(lit), SPECIAL)
        self.assertNotIn("\n", lit)
        self.assertNotIn(" ", lit)          # Typst would read it as a line break in source

    def test_markup_never_raw(self):
        """Every text of the source reaches the .typ only inside string literals."""
        job, src = generate("tests/fixtures/showcase/text.txt", "a4-report", "print")
        body = src.split("// ===== story 1")[1]
        # remove string literals; no source words may remain outside them
        outside = re.sub(r'"(?:[^"\\]|\\.)*"', '""', body)
        for word in ("Příkladová", "studánka", "krajina", "www.priklad.cz"):
            self.assertNotIn(word, outside)


class Helpers(unittest.TestCase):
    def test_weights(self):
        self.assertEqual(B.weight_of("Bold Italic"), (700, True))
        self.assertEqual(B.weight_of("SemiBold"), (600, False))
        self.assertEqual(B.weight_of("Medium"), (500, False))
        self.assertEqual(B.weight_of("Italic"), (400, True))
        self.assertEqual(B.weight_of("Black"), (900, False))
        self.assertEqual(B.weight_of(None), (400, False))

    def test_cmyk_to_rgb(self):
        self.assertEqual(B.cmyk_to_rgb(0, 0, 0, 100), (0, 0, 0))
        self.assertEqual(B.cmyk_to_rgb(0, 0, 0, 0), (255, 255, 255))
        self.assertEqual(B.cmyk_to_rgb(100, 60, 0, 10), (0, 92, 230))

    def test_tab_cells_toc(self):
        # square preset toc1: lead tab, stops R(w-40) L(w-33) R(w): title flush right, page after it
        w = 400
        cells = B.tab_cells([("RightAlign", w - 40), ("LeftAlign", w - 33), ("RightAlign", w)], 3, w)
        self.assertEqual([(a, b) for a, b, _ in cells], [(0, w - 40), (w - 40, w - 33), (w - 33, w)])
        self.assertEqual(cells[0][2], [("seg", 0), ("fill", None), ("seg", 1)])
        self.assertEqual(cells[2][2], [("seg", 2)])
        # one right stop: title left, page flush right
        cells = B.tab_cells([("RightAlign", w)], 2, w)
        self.assertEqual(cells, [(0, w, [("seg", 0), ("fill", None), ("seg", 1)])])
        # more tabs than stops: the rest become spaces
        cells = B.tab_cells([], 3, w)
        self.assertEqual(cells[0][2], [("seg", 0), ("space", None), ("seg", 1), ("space", None), ("seg", 2)])


class Generate(unittest.TestCase):
    def test_all_examples_both_targets(self):
        for src in SOURCES:
            for preset in PRESETS:
                for target in ("print", "screen"):
                    with self.subTest(src=src, preset=preset, target=target):
                        job, typ = generate(src, preset, target)
                        self.assertIn("#set document(title:", typ)
                        self.assertEqual(typ.count("<pp-story>"), len(load(src, preset)[1]) + 1)
                        self.assertEqual(typ.count("{"), typ.count("}"))
                        self.assertEqual(typ.count("("), typ.count(")"))
                        self.assertTrue(job.fonts_needed)
                        if target == "print":
                            self.assertIn("bleed: 8.504pt", typ)          # 3 mm
                            self.assertIn("cmyk(0%, 0%, 0%, 100%)", typ)
                            self.assertNotIn("rgb(", typ)
                        else:
                            self.assertNotIn("bleed:", typ)
                            self.assertNotIn("cmyk(", typ)

    def test_print_geometry_and_marks(self):
        _, typ = generate("examples/sample-report/text.txt", "annual-report-215-square", "print", marks=True)
        self.assertIn("width: 609.449pt", typ)                    # 215 mm trim
        self.assertIn("binding: left", typ)
        self.assertIn("margin: (inside: 48.189pt, outside: 48.189pt", typ)
        self.assertIn("bleed: 25.512pt", typ)                     # slug: 3 mm bleed + 5 mm marks + 1 mm
        self.assertIn("pdf.artifact", typ)
        self.assertIn("rotate(-90deg", typ)                       # vertical folio
        _, screen = generate("examples/sample-report/text.txt", "annual-report-215-square", "screen")
        self.assertIn("margin: (left: 48.189pt", screen)
        self.assertNotIn("pp-reg", screen)

    def test_headings_toc_and_spans(self):
        job, typ = generate("tests/fixtures/showcase/text.txt", "annual-report-215-square", "print")
        self.assertIn("#outline(title: none, depth: 2)", typ)
        self.assertIn('supplement: [h1]', typ)
        # cover and TOC headings are bookmarked but not listed
        self.assertRegex(typ, r'heading\(level: 1, outlined: false, bookmarked: true, supplement: \[h1\], \{"Příkladová')
        # an h3 straight after an h1… is never a skipped level
        levels = [int(x) for x in re.findall(r"heading\(level: (\d)", typ)]
        for a, b in zip([0] + levels, levels):
            self.assertLessEqual(b, a + 1)
        self.assertIn("#pp-balanced(2,", typ)                    # columns before a spanning h2
        self.assertIn("list(marker: box(width: 14pt", typ)
        self.assertIn("enum(numbering:", typ)

    def test_url_breaks_only_after_slash(self):
        _, typ = generate("examples/sample-report/text.txt", "a4-report", "print")
        self.assertIn('box("https://www.priklad.cz/"); "\\u{200b}"; box("projekty/")', typ)
        _, screen = generate("examples/sample-report/text.txt", "a4-report", "screen")
        self.assertIn('link("https://www.priklad.cz/projekty/studanka-u-lipove-zaverecna-zprava-2025"', screen)
        self.assertIn('link("mailto:info@priklad.cz"', screen)

    def test_typography_characters_kept(self):
        _, typ = generate("examples/bilingual/text.txt", "a4-report", "print")
        self.assertIn("1 254 300 Kč", typ)        # Czech digit groups + nbsp before unit
        self.assertIn("„So ein Dach", typ)                        # German story, German quotes
        body = typ.split("// ===== story 1")[1]                   # (the title metadata is raw text)
        self.assertNotRegex(body, r" [–—] ")                      # no dash after a breakable space

    def test_screen_colour_override(self):
        cfg, stories = load("examples/sample-report/text.txt", "a4-report")
        cfg["pdf"] = {"rgb": {"Accent": "#1a4f9c"}}
        job = B.Job(cfg, target="screen", lang="cs", base=SKILL)
        self.assertIn('rgb("#1a4f9c")', job.typ(stories))

    def test_image_resolution(self):
        import struct
        import zlib
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "pic.png"
            raw = zlib.compress(b"".join(b"\x00" + b"\x80" * 3 * 600 for _ in range(400)))
            chunk = lambda t, x: struct.pack(">I", len(x)) + t + x + struct.pack(">I", zlib.crc32(t + x) & 0xffffffff)  # noqa: E731
            p.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 600, 400, 8, 2, 0, 0, 0))
                          + chunk(b"IDAT", raw) + chunk(b"IEND", b""))
            t = Path(d) / "t.txt"
            t.write_text("=== A | cols=1\n@text Picture:\n@img pic.png | grey square\n", encoding="utf-8")
            cfg = json.loads((SKILL / "presets/a4-report/styles.json").read_text(encoding="utf-8"))
            st = tagged.read(t, dict(cfg["paragraph_styles"], img={}), {})
            job = B.Job(cfg, target="print", base=Path(d))
            typ = job.typ(st)
            self.assertIn('alt: "grey square"', typ)
            im = job.images[0]
            self.assertEqual((im["width"], im["height"], im["space"]), (600, 400, "RGB"))
            self.assertEqual(im["ppi"], 92)                       # 600 px over 165 mm
            self.assertIn("300 needed", im["warn"])
            self.assertIn("RGB image", im["warn"])


if __name__ == "__main__":
    unittest.main()
