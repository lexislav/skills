"""PDF post-processing on a minimal hand-made PDF: BleedBox by incremental update, output
intent, inspection. No Typst needed."""
import re
import struct
import sys
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import pdfbox  # noqa: E402

MM = 72 / 25.4


def minimal_pdf(pages=2, trim=True):
    """A valid PDF, written by hand: two pages 216 × 303 mm (A4 + 3 mm bleed), each with a
    TrimBox, a CMYK content stream, a font and a link."""
    media = [0, 0, round(216 * MM, 4), round(303 * MM, 4)]
    b = round(3 * MM, 4)
    tb = f"/TrimBox [{b} {b} {media[2] - b:.4f} {media[3] - b:.4f}]" if trim else ""
    content = zlib.compress(b"q 0 0 0 1 k BT /F1 12 Tf 72 720 Td (Hi) Tj ET 1 0 0 0 K 0 0 m 10 10 l S Q")
    objs = {
        1: b"<< /Type /Catalog /Pages 2 0 R /Lang (cs) /Outlines 9 0 R /MarkInfo << /Marked true >> >>",
        2: b"<< /Type /Pages /Count %d /Kids [%s] /MediaBox [%s] >>" % (
            pages, b" ".join(b"%d 0 R" % (10 + i) for i in range(pages)), " ".join(map(str, media)).encode()),
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /ABCDEF+Demo /FontDescriptor 4 0 R >>",
        4: b"<< /Type /FontDescriptor /FontName /ABCDEF+Demo /FontFile3 5 0 R >>",
        5: b"<< /Length 3 >>\nstream\nabc\nendstream",
        6: b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(content) + content + b"\nendstream",
        7: b"<< /Type /Annot /Subtype /Link /Rect [0 0 10 10] /A << /S /URI /URI (https://example.cz) >> >>",
        8: b"<< /Title (Demo \\(test\\)) /Producer (hand) >>",
        9: b"<< /Type /Outlines /First 20 0 R /Last 20 0 R /Count 1 >>",
        20: b"<< /Title (One) /Parent 9 0 R >>",
    }
    for i in range(pages):
        objs[10 + i] = (b"<< /Type /Page /Parent 2 0 R %s /Resources << /Font << /F1 3 0 R >> >> "
                        b"/Contents 6 0 R /Annots [7 0 R] >>" % tb.encode())
    out = bytearray(b"%PDF-1.7\n%\x80\x80\n")
    offs = {}
    for n in sorted(objs):
        offs[n] = len(out)
        out += b"%d 0 obj\n" % n + objs[n] + b"\nendobj\n"
    size = max(objs) + 1
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f\r\n" % size
    for n in range(1, size):
        out += (b"%010d 00000 n\r\n" % offs[n]) if n in offs else b"0000000000 65535 f\r\n"
    out += b"trailer\n<< /Size %d /Root 1 0 R /Info 8 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, xref)
    return bytes(out), media, b


class Boxes(unittest.TestCase):
    def test_bleed_box_incremental(self):
        data, media, b = minimal_pdf()
        new = pdfbox.add_bleed_box(data, 3 * MM)
        self.assertTrue(new.startswith(data), "an incremental update keeps the original bytes")
        self.assertEqual(new.count(b"startxref"), 2)
        self.assertIn(b"/Prev %d" % int(re.findall(rb"startxref\s+(\d+)", data)[-1]), new)
        pdf = pdfbox.Pdf(new)
        pages = pdf.pages()
        self.assertEqual(len(pages), 2)
        for _, p in pages:
            self.assertEqual([round(x, 3) for x in p["MediaBox"]], [round(x, 3) for x in media])
            trim = p["TrimBox"]
            bleed = p["BleedBox"]
            self.assertAlmostEqual(bleed[0], trim[0] - 3 * MM, places=3)
            self.assertAlmostEqual(bleed[3], trim[3] + 3 * MM, places=3)
            # here the bleed reaches the MediaBox exactly
            for x, y in zip(bleed, media):
                self.assertAlmostEqual(x, y, places=3)
            self.assertIn("Resources", p)                  # the rest of the page dict is kept

    def test_bleed_is_clipped_to_media(self):
        data, media, b = minimal_pdf()
        info = pdfbox.inspect(pdfbox.add_bleed_box(data, 10 * MM))
        self.assertEqual(info["pages"][0]["BleedBox"], info["pages"][0]["MediaBox"])

    def test_without_trim_box(self):
        data, media, b = minimal_pdf(pages=1, trim=False)
        p = pdfbox.Pdf(pdfbox.add_bleed_box(data, 3 * MM)).pages()[0][1]
        self.assertEqual(p["TrimBox"], p["MediaBox"])
        self.assertEqual(p["BleedBox"], p["MediaBox"])

    def test_output_intent(self):
        data, _, _ = minimal_pdf()
        icc = b"fake icc profile bytes" * 10
        new = pdfbox.add_bleed_box(data, 3 * MM, icc=icc, output_condition="FOGRA39")
        pdf = pdfbox.Pdf(new)
        oi = pdf.get(pdf.root()["OutputIntents"][0])
        self.assertEqual(oi["S"], "GTS_PDFX")
        self.assertEqual(oi["OutputConditionIdentifier"], b"FOGRA39" if isinstance(oi["OutputConditionIdentifier"], bytes) else "FOGRA39")
        prof = pdf.get(oi["DestOutputProfile"])
        self.assertEqual(prof.data(), icc)
        self.assertEqual(prof.dict["N"], 4)
        self.assertEqual(pdf.root()["Lang"], b"cs")       # the catalog keeps its entries

    def test_twice(self):
        data, _, _ = minimal_pdf()
        once = pdfbox.add_bleed_box(data, 3 * MM)
        twice = pdfbox.add_bleed_box(once, 2 * MM)
        p = pdfbox.Pdf(twice).pages()[0][1]
        self.assertAlmostEqual(p["BleedBox"][0], p["TrimBox"][0] - 2 * MM, places=3)

    def test_refuses_xref_streams(self):
        bad = b"%PDF-1.7\n1 0 obj\n<< /Type /XRef >>\nstream\n\nendstream\nendobj\nstartxref\n9\n%%EOF\n"
        with self.assertRaises(pdfbox.PdfError):
            pdfbox.Pdf(bad)


class Inspect(unittest.TestCase):
    def test_inspect(self):
        data, _, _ = minimal_pdf()
        info = pdfbox.inspect(data)
        self.assertEqual(len(info["pages"]), 2)
        self.assertEqual(info["fonts"], {"ABCDEF+Demo": True})
        self.assertEqual(info["color_ops"], {"CMYK": 4})
        self.assertEqual(info["links"], ["https://example.cz", "https://example.cz"])
        self.assertEqual(info["bookmarks"], 1)
        self.assertEqual(info["title"], "Demo (test)")
        self.assertTrue(info["tagged"])

    def test_colour_spaces_are_named(self):
        def icc_v2(text):
            tag = b"desc" + b"\0" * 4 + struct.pack(">I", len(text) + 1) + text.encode() + b"\0"
            return b"\0" * 128 + struct.pack(">I4sII", 1, b"desc", 144, len(tag)) + tag

        def icc_v4(text):
            raw = text.encode("utf-16-be")
            tag = b"mluc" + b"\0" * 4 + struct.pack(">II2s2sII", 1, 12, b"en", b"US", len(raw), 28) + raw
            return b"\0" * 128 + struct.pack(">I4sII", 1, b"desc", 144, len(tag)) + tag

        self.assertEqual(pdfbox.icc_description(icc_v2("sRGB IEC61966-2.1")), "sRGB IEC61966-2.1")
        self.assertEqual(pdfbox.icc_description(icc_v4("Coated FOGRA39")), "Coated FOGRA39")
        self.assertIsNone(pdfbox.icc_description(b"short"))

        class Stub:                                # pdf.get for direct objects
            def get(self, o):
                return o
        N = pdfbox.Name
        spaces = {N("CS0"): [N("ICCBased"), pdfbox.Stream({"N": 3}, icc_v2("sRGB"))],
                  N("CS1"): [N("Separation"), N("Gold"), N("DeviceCMYK"), {}]}
        info = {"color_ops": {}}
        pdfbox._scan_ops(b"/CS0 cs 1 0 0 scn 0 1 0 scn /CS1 CS 0.5 SCN 0 0 0 1 k 0.5 g 1 0 0 rg "
                         b"/DeviceCMYK cs 0 0 0 1 sc", info, Stub(), spaces)
        self.assertEqual(info["color_ops"], {"ICC-based RGB (sRGB)": 2, "Separation (Gold)": 1,
                                             "CMYK": 2, "Gray": 1, "RGB": 1})

    def test_parser_values(self):
        p = pdfbox.Parser(b"<< /A [1 0 R 2.5 -3 (x\\)y) <48 49> /N true null] /B << /C /D >> >>")
        v = p.value()
        self.assertEqual(v["A"], [pdfbox.Ref(1, 0), 2.5, -3, b"x)y", b"HI", "N", True, None])
        self.assertEqual(v["B"], {"C": "D"})
        self.assertEqual(pdfbox.Parser(pdfbox.dump(v)).value(), v)


if __name__ == "__main__":
    unittest.main()
