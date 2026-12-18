"""Build smoke tests: every example × preset builds, the zip is a valid IDML, XML parses."""
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.dom import minidom

SKILL = Path(__file__).resolve().parent.parent
BUILD = SKILL / "scripts" / "build_idml.py"
CASES = [
    ("examples/sample-report/text.txt", "presets/a4-report/styles.json", "cs"),
    ("examples/sample-report/text.txt", "presets/annual-report-215-square/styles.json", "cs"),
    ("examples/bilingual/text.txt", "presets/a4-report/styles.json", "cs"),
]


def build(text, styles, lang, out):
    r = subprocess.run([sys.executable, str(BUILD), str(SKILL / text), str(SKILL / styles), "-o", str(out),
                        "--lang", lang], capture_output=True, text=True)
    if r.returncode:
        raise AssertionError(r.stdout + r.stderr)
    return r.stdout


class Build(unittest.TestCase):
    def test_examples_build(self):
        with tempfile.TemporaryDirectory() as d:
            for i, (text, styles, lang) in enumerate(CASES):
                with self.subTest(text=text, styles=styles):
                    out = Path(d) / f"t{i}.idml"
                    report = build(text, styles, lang, out)
                    z = zipfile.ZipFile(out)
                    names = z.namelist()
                    self.assertEqual(names[0], "mimetype")
                    self.assertEqual(z.getinfo("mimetype").compress_type, zipfile.ZIP_STORED)
                    for n in names:
                        if n.endswith(".xml"):
                            minidom.parseString(z.read(n))
                    self.assertIn("Typography leftovers:\n  none", report)

    def test_bilingual_languages(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "b.idml"
            build(*CASES[2], out)
            z = zipfile.ZipFile(out)
            de = z.read("Stories/Story_u_st02.xml").decode()
            en = z.read("Stories/Story_u_st03.xml").decode()
            self.assertIn('AppliedLanguage="$ID/German: 2006 Reform"', de)
            self.assertIn("„So ein Dach", de)
            self.assertIn("“We haven’t", en)
            styles = z.read("Resources/Styles.xml").decode()
            self.assertIn('AppliedLanguage="$ID/Czech"', styles)
            # no line may start with a dash: every spaced dash has a no-break space before it
            for n in z.namelist():
                if n.startswith("Stories/"):
                    text = "".join(re.findall(r"<Content>(.*?)</Content>", z.read(n).decode()))
                    self.assertNotRegex(text, r" [–—] ")

    def test_balance_and_runts(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "s.idml"
            build(*CASES[0], out)
            styles = zipfile.ZipFile(out).read("Resources/Styles.xml").decode()
            h1 = re.search(r'<ParagraphStyle Self="ParagraphStyle/Heading 1".*?</ParagraphStyle>', styles).group(0)
            body = re.search(r'<ParagraphStyle Self="ParagraphStyle/Body".*?</ParagraphStyle>', styles).group(0)
            self.assertIn("<BalanceRaggedLines type=\"enumeration\">FullyBalanced</BalanceRaggedLines>", h1)
            self.assertIn("NoBalancing", body)
            self.assertIn("GrepExpression", body)
            self.assertIn('Composer="HL Composer"', styles)

    def test_image_line_becomes_placeholder(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "t.txt"
            src.write_text("=== 01 A\n@h1 Title\n@img pics/a.jpg | A chapel\n@text Body.\n", encoding="utf-8")
            out = Path(d) / "i.idml"
            report = build(src, "presets/a4-report/styles.json", "en", out)
            self.assertIn("@img pics/a.jpg – placed as a placeholder paragraph (@pokyn)", report)
            story = zipfile.ZipFile(out).read("Stories/Story_u_st01.xml").decode()
            self.assertIn("[image: pics/a.jpg\u00a0– A chapel]", story)
            self.assertIn('AppliedParagraphStyle="ParagraphStyle/Note to designer"', story)

    def test_single_command_from_markdown(self):
        cli = SKILL / "scripts" / "idml_publisher.py"
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "md.idml"
            r = subprocess.run([sys.executable, str(cli), "build", str(SKILL / "examples/sample-report/source.md"),
                                "--lang", "cs", "--map", "perex=quote", "-o", str(out)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue(out.exists())
            self.assertTrue((Path(d) / "md.draft.txt").exists())
            r = subprocess.run([sys.executable, str(cli), "typo", "fr", "Oui!"], capture_output=True, text=True)
            self.assertEqual(r.stdout.splitlines()[0], "Oui^!")


if __name__ == "__main__":
    unittest.main()
