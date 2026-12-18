"""EPUB build tests: every example × preset builds; the package structure, the XML, the
navigation, the languages and the CSS classes are checked. epubcheck runs when it is installed."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

SKILL = Path(__file__).resolve().parent.parent
CLI = SKILL / "scripts" / "epub_publisher.py"
CASES = [
    ("examples/sample-report/text.txt", "a4-report"),
    ("examples/sample-report/text.txt", "annual-report-215-square"),
    ("examples/bilingual/text.txt", "a4-report"),
]
X = "{http://www.w3.org/1999/xhtml}"
OPF = "{http://www.idpf.org/2007/opf}"
DC = "{http://purl.org/dc/elements/1.1/}"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
EPUBCHECK = os.environ.get("EPUBCHECK") or shutil.which("epubcheck")


def build(source, out, *args):
    r = subprocess.run([sys.executable, str(CLI), "build", str(SKILL / source), "-o", str(out), "--lang", "cs", *args],
                       capture_output=True, text=True, env=dict(os.environ, SOURCE_DATE_EPOCH="1765000000"))
    if r.returncode:
        raise AssertionError(r.stdout + r.stderr)
    return r.stdout


def parts(path):
    z = zipfile.ZipFile(path)
    return z, {n: z.read(n) for n in z.namelist()}


class Package(unittest.TestCase):
    def test_examples_build(self):
        with tempfile.TemporaryDirectory() as d:
            for i, (text, preset) in enumerate(CASES):
                with self.subTest(text=text, preset=preset):
                    out = Path(d) / f"t{i}.epub"
                    report = build(text, out, "--preset", preset)
                    self.assertIn("Typography leftovers:\n  none", report)
                    z, files = parts(out)
                    names = z.namelist()
                    # mimetype: first, stored, no extra field, exact content
                    self.assertEqual(names[0], "mimetype")
                    info = z.getinfo("mimetype")
                    self.assertEqual(info.compress_type, zipfile.ZIP_STORED)
                    self.assertEqual(info.extra, b"")
                    self.assertEqual(files["mimetype"], b"application/epub+zip")
                    with open(out, "rb") as f:
                        self.assertEqual(f.read(38)[30:], b"mimetype")
                    # container → OPF
                    root = ET.fromstring(files["META-INF/container.xml"])
                    rf = root.find(".//{urn:oasis:names:tc:opendocument:xmlns:container}rootfile")
                    self.assertEqual(rf.get("full-path"), "OEBPS/content.opf")
                    # every XML part is well-formed
                    for n in names:
                        if n.endswith((".xhtml", ".opf", ".ncx", ".xml")):
                            ET.fromstring(files[n])
                    # every manifest item exists, and every file is in the manifest
                    opf = ET.fromstring(files["OEBPS/content.opf"])
                    hrefs = {"OEBPS/" + it.get("href") for it in opf.iter(OPF + "item")}
                    self.assertEqual(hrefs, {n for n in names if n.startswith("OEBPS/") and n != "OEBPS/content.opf"})

    def test_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "m.epub"
            build(CASES[2][0], out, "--author", "A. Author")
            _, files = parts(out)
            opf = ET.fromstring(files["OEBPS/content.opf"])
            md = opf.find(OPF + "metadata")
            self.assertEqual(opf.get("version"), "3.0")
            ident = md.find(DC + "identifier")
            self.assertEqual(opf.get("unique-identifier"), ident.get("id"))
            self.assertTrue(ident.text.startswith("urn:uuid:"))
            self.assertTrue(md.find(DC + "title").text.startswith("Příkladová krajina"))
            self.assertEqual([e.text for e in md.findall(DC + "language")], ["cs", "de", "en"])
            self.assertEqual(md.find(DC + "creator").text, "A. Author")
            mod = [m.text for m in md.findall(OPF + "meta") if m.get("property") == "dcterms:modified"]
            self.assertEqual(len(mod), 1)
            self.assertRegex(mod[0], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
            nav = [i for i in opf.iter(OPF + "item") if i.get("properties") == "nav"]
            self.assertEqual(len(nav), 1)

    def test_reproducible(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "a.epub", Path(d) / "b.epub"
            build(CASES[0][0], a)
            build(CASES[0][0], b)
            self.assertEqual(a.read_bytes(), b.read_bytes())


class Content(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "b.epub"
        build(CASES[2][0], cls.out)
        _, cls.files = parts(cls.out)
        cls.rep = Path(cls.tmp.name) / "r.epub"
        build(CASES[0][0], cls.rep)
        _, cls.rfiles = parts(cls.rep)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_one_file_per_story_with_lang(self):
        langs = {}
        for n in ("OEBPS/text/s01.xhtml", "OEBPS/text/s02.xhtml", "OEBPS/text/s03.xhtml"):
            root = ET.fromstring(self.files[n])
            self.assertEqual(root.get("lang"), root.get(XML_LANG))
            langs[n[-9:-6]] = root.get("lang")
        self.assertEqual(langs, {"s01": "cs", "s02": "de", "s03": "en"})

    def test_nav_from_headings(self):
        nav = ET.fromstring(self.rfiles["OEBPS/nav.xhtml"])
        toc = next(n for n in nav.iter(X + "nav") if n.get("{http://www.idpf.org/2007/ops}type") == "toc")
        top = toc.find(X + "ol").findall(X + "li")
        self.assertEqual([li.find(X + "a").text for li in top], ["Výroční zpráva 2025", "Projekty", "Kontakty"])
        sub = top[1].find(X + "ol").findall(X + "li")
        self.assertEqual([li.find(X + "a").text for li in sub], ["Kaplička sv.\u00a0Anny", "Studánka u\u00a0Lipové"])
        # every link points to an existing id
        for a in toc.iter(X + "a"):
            f, _, frag = a.get("href").partition("#")
            page = ET.fromstring(self.rfiles["OEBPS/" + f])
            ids = {e.get("id") for e in page.iter() if e.get("id")}
            self.assertIn(frag, ids, a.get("href"))
        # NCX mirrors it
        ncx = self.rfiles["OEBPS/toc.ncx"].decode()
        self.assertEqual(ncx.count("<navPoint "), 5)

    def test_h2_does_not_nest_across_stories(self):
        nav = self.files["OEBPS/nav.xhtml"].decode()
        self.assertNotIn("<ol>\n<li><a href=\"text/s03", nav)

    def test_classes_and_css(self):
        css = self.rfiles["OEBPS/css/book.css"].decode()
        used = set()
        for n, data in self.rfiles.items():
            if n.startswith("OEBPS/text/"):
                for e in ET.fromstring(data).iter():
                    tag = e.tag.replace(X, "")
                    for c in (e.get("class") or "").split():
                        if tag in ("p", "li", "ul", "ol") or re.match(r"h\d$", tag):
                            used.add(f"{tag}.{c}")
                        elif tag == "span" and c != "tab":
                            used.add(f"span.{c}")
        self.assertIn("p.text", used)
        self.assertIn("li.odrk", used)
        for sel in used:
            self.assertRegex(css, re.escape(sel) + r"[ ,.{]", sel)
        rule = lambda sel: re.search(re.escape(sel) + r" \{(.*?)\}", css, re.S).group(1)  # noqa: E731
        self.assertIn("text-wrap: balance", rule("h1.h1"))
        self.assertIn("text-wrap: balance", rule("p.quote"))
        self.assertIn("text-wrap: pretty", rule("p.text"))
        self.assertIn("white-space: nowrap", rule("span.nb"))
        self.assertIn("hyphens: none", rule("span.url"))
        self.assertIn("hyphens: auto", rule("body"))
        self.assertIn("orphans: 2", rule("body"))

    def test_typography_characters(self):
        cs = self.files["OEBPS/text/s01.xhtml"].decode("utf-8")
        self.assertIn("v\u00a0Praze", cs)
        self.assertIn("1\u202f254\u202f300\u00a0Kč", cs)
        self.assertIn("„Takovou", cs)
        de = self.files["OEBPS/text/s02.xhtml"].decode("utf-8")
        self.assertIn("„So ein Dach", de)
        en = self.files["OEBPS/text/s03.xhtml"].decode("utf-8")
        self.assertIn("“We haven’t", en)
        for n, data in self.files.items():
            if n.startswith("OEBPS/text/"):
                text = re.sub(r"<[^>]+>", "", data.decode("utf-8"))
                self.assertNotRegex(text, r" [–—] ", n)      # no line may start with a dash
                self.assertNotIn("\u2028", data.decode("utf-8"))
                self.assertNotIn("&#", data.decode("utf-8"))   # characters as they are, not as entities

    def test_left_out_and_br(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "t.txt"
            src.write_text("=== 01 A\n@pokyn Designer: photo here\n@h1 First<br>line\n@toc1 Chapter<tab>3\n"
                           "@text Body with {sup:1} and {b:bold}.\n", encoding="utf-8")
            out = Path(d) / "t.epub"
            report = build(src, out)
            self.assertIn("line 2: @pokyn", report)
            self.assertIn("line 4: @toc1", report)
            page = zipfile.ZipFile(out).read("OEBPS/text/s01.xhtml").decode()
            self.assertIn('<h1 class="h1" id="s01-h1">First<br/>line</h1>', page)
            self.assertNotIn("Designer", page)
            self.assertIn('<span class="sup">1</span>', page)


class Command(unittest.TestCase):
    def test_from_markdown_with_cover(self):
        png = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4"
               b"\x89\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")
        with tempfile.TemporaryDirectory() as d:
            cover = Path(d) / "c.png"
            cover.write_bytes(png)
            out = Path(d) / "md.epub"
            build("examples/sample-report/source.md", out, "--map", "perex=quote", "--cover", str(cover),
                  "--title", "Sample")
            self.assertTrue((Path(d) / "md.draft.txt").exists())
            _, files = parts(out)
            opf = files["OEBPS/content.opf"].decode()
            self.assertIn('properties="cover-image"', opf)
            self.assertIn('<itemref idref="cover"/>', opf.split("<spine")[1].split("itemref")[0] + "itemref"
                          + opf.split("<spine")[1].split("itemref")[1])
            self.assertIn("<dc:title>Sample</dc:title>", opf)
            self.assertEqual(files["OEBPS/images/cover.png"], png)

    def test_typo(self):
        r = subprocess.run([sys.executable, str(CLI), "typo", "fr", "Oui!"], capture_output=True, text=True)
        self.assertEqual(r.stdout.splitlines()[0], "Oui^!")


@unittest.skipUnless(EPUBCHECK, "epubcheck not installed (set EPUBCHECK or put it on PATH)")
class EpubCheck(unittest.TestCase):
    def test_epubcheck(self):
        with tempfile.TemporaryDirectory() as d:
            for i, (text, preset) in enumerate(CASES):
                out = Path(d) / f"c{i}.epub"
                build(text, out, "--preset", preset)
                cmd = ["java", "-jar", EPUBCHECK] if EPUBCHECK.endswith(".jar") else [EPUBCHECK]
                r = subprocess.run(cmd + [str(out)], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
