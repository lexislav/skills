"""End-to-end builds with Typst: both targets, both presets, boxes, bookmarks, links, escaping.
Skipped when Typst is not installed. Fonts that are not installed (commercial preset fonts,
Georgia on Linux) are mapped to Libertinus Serif, which ships inside Typst."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(SKILL / "tests"))
import build_typ as B  # noqa: E402
import engine  # noqa: E402
import pdfbox  # noqa: E402

CLI = SKILL / "scripts" / "pdf_publisher.py"
EXE = engine.find()
MM = 72 / 25.4
TRIM = {"a4-report": (210, 297), "annual-report-215-square": (215, 215)}
CASES = [("examples/sample-report/text.txt", "a4-report"),
         ("examples/sample-report/text.txt", "annual-report-215-square"),
         ("examples/bilingual/text.txt", "a4-report"),
         ("examples/bilingual/text.txt", "annual-report-215-square"),
         ("tests/fixtures/showcase/text.txt", "annual-report-215-square")]


def font_map(preset):
    """--font-map arguments for the families of a preset that Typst cannot see here."""
    cfg = json.loads((SKILL / "presets" / preset / "styles.json").read_text(encoding="utf-8"))
    fams = {p["font"] for p in cfg["paragraph_styles"].values() if "font" in p}
    fams |= {c["font"] for c in cfg.get("character_styles", {}).values() if "font" in c}
    have = {f.lower() for f in engine.fonts(EXE)}
    out = []
    for f in sorted(fams):
        if f.lower() not in have:
            out += ["--font-map", f"{f}=Libertinus Serif"]
    return out


def build(src, preset, target, out, *extra):
    cmd = [sys.executable, str(CLI), "build", str(SKILL / src), "--preset", preset, "--lang", "cs",
           "--target", target, "--allow-font-fallback", "-o", str(out), *font_map(preset), *extra]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise AssertionError(f"build failed ({r.returncode}):\n{r.stdout}\n{r.stderr}")
    return r.stdout


def close(a, b, tol=0.05):
    return all(abs(x - y) < tol for x, y in zip(a, b))


@unittest.skipUnless(EXE, "Typst is not installed")
class Compile(unittest.TestCase):
    def test_print_boxes_and_colour(self):
        with tempfile.TemporaryDirectory() as d:
            for src, preset in CASES:
                with self.subTest(src=src, preset=preset):
                    out = Path(d) / "p.pdf"
                    report = build(src, preset, "print", out)
                    info = pdfbox.inspect(out.read_bytes())
                    w, h = (x * MM for x in TRIM[preset])
                    b = 3 * MM
                    for p in info["pages"]:
                        self.assertTrue(close(p["MediaBox"], [0, 0, w + 2 * b, h + 2 * b]), p)
                        self.assertTrue(close(p["TrimBox"], [b, b, w + b, h + b]), p)
                        self.assertTrue(close(p["BleedBox"], p["MediaBox"]), p)
                    self.assertEqual(set(info["color_ops"]), {"CMYK"})
                    self.assertTrue(all(info["fonts"].values()), "all fonts embedded")
                    self.assertTrue(all("+" in f for f in info["fonts"]), "all fonts subset")
                    self.assertGreaterEqual(info["bookmarks"], 1)
                    self.assertIn(f"Pages: {len(info['pages'])}", report)

    def test_marks_extend_the_page(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "m.pdf"
            build("examples/sample-report/text.txt", "annual-report-215-square", "print", out, "--marks", "--bleed", "5")
            p = pdfbox.inspect(out.read_bytes())["pages"][0]
            w = 215 * MM
            ext = (5 + 5 + 1) * MM                          # bleed + mark length + gap
            self.assertTrue(close(p["MediaBox"], [0, 0, w + 2 * ext, w + 2 * ext]), p)
            self.assertTrue(close(p["TrimBox"], [ext, ext, w + ext, w + ext]), p)
            self.assertTrue(close(p["BleedBox"], [ext - 5 * MM, ext - 5 * MM, w + ext + 5 * MM, w + ext + 5 * MM]), p)

    def test_screen(self):
        with tempfile.TemporaryDirectory() as d:
            for src, preset in CASES:
                with self.subTest(src=src, preset=preset):
                    out = Path(d) / "s.pdf"
                    report = build(src, preset, "screen", out)
                    info = pdfbox.inspect(out.read_bytes())
                    w, h = (x * MM for x in TRIM[preset])
                    for p in info["pages"]:
                        self.assertTrue(close(p["MediaBox"], [0, 0, w, h]), p)
                        self.assertNotIn("BleedBox", p)
                    self.assertNotIn("CMYK", info["color_ops"])
                    self.assertTrue(info["tagged"])
                    self.assertEqual(info["lang"], b"cs")
                    self.assertTrue(info["title"])
                    self.assertGreaterEqual(info["bookmarks"], 1)
                    self.assertIn("Standard: PDF/A-2A + PDF/UA-1", report)
                    self.assertRegex(report, r"\n  ICC-based RGB \(sRGB[^)]*\): \d+")
                    if "sample-report" in src:
                        self.assertIn("https://www.priklad.cz/projekty/studanka-u-lipove-zaverecna-zprava-2025",
                                      info["links"])
                        self.assertIn("mailto:info@priklad.cz", info["links"])

    def test_showcase_toc_and_balance(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "sc.pdf"
            report = build("tests/fixtures/showcase/text.txt", "annual-report-215-square", "screen", out)
            info = pdfbox.inspect(out.read_bytes())
            self.assertEqual(info["bookmarks"], 9)
            internal = [x for x in info["links"] if x == "internal"]
            self.assertEqual(len(internal), 6)                # 6 TOC entries (cover and TOC left out)
            self.assertRegex(report, r"p\.\s+4–5\s+03 Projekty")

    def test_pages_minimum_pads(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / "t.txt"
            t.write_text("=== Cover | master=none pages=2\n@h1 Title\n=== Body\n@text Text.\n", encoding="utf-8")
            out = Path(d) / "pad.pdf"
            report = build(t, "a4-report", "print", out)
            self.assertEqual(len(pdfbox.inspect(out.read_bytes())["pages"]), 3)
            self.assertIn("+1 empty", report)

    def test_escaping_round_trip_in_typst(self):
        from test_typ import SPECIAL
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / "e.typ"
            t.write_text(f"#metadata({B.typ_str(SPECIAL)}) <probe>\n", encoding="utf-8")
            r = subprocess.run([EXE, "eval", "query(<probe>).first().value", "--in", str(t)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout), SPECIAL)

    def test_missing_font_fails_clearly(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, str(CLI), "build", str(SKILL / "examples/sample-report/text.txt"),
                                "--font-map", "Georgia=No Such Font Family", "-o", str(Path(d) / "x.pdf")],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)
            self.assertIn("font family not found: No Such Font Family", r.stdout)
            self.assertIn("asked for by paragraph style @", r.stdout)
            self.assertFalse((Path(d) / "x.pdf").exists())


class NoEngine(unittest.TestCase):
    def test_without_typst_writes_typ(self):
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ, TYPST=str(Path(d) / "missing-typst"))
            r = subprocess.run([sys.executable, str(CLI), "build", str(SKILL / "examples/bilingual/text.txt"),
                                "-o", str(Path(d) / "b.pdf")], capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
            self.assertIn("Typst is not installed", r.stdout)
            self.assertTrue(re.search(r"brew install typst|cargo install|winget", r.stdout))
            self.assertTrue((Path(d) / "b.typ").exists())


if __name__ == "__main__":
    unittest.main()
