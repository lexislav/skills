# Analysing a reference layout (PDF)

Needs PyMuPDF in a scratch venv: `python3 -m venv venv && venv/bin/pip install pymupdf`.

## Fonts, sizes, colours, positions

```python
import pymupdf, collections
d = pymupdf.open("reference.pdf")
print(len(d), "pages", d[0].rect)                # page size in pt (mm = pt / 72 * 25.4)
c = collections.Counter()
for p in d:
    for b in p.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                c[(s["font"], round(s["size"], 1))] += len(s["text"])
for k, v in c.most_common(15): print(k, v)       # most common = body text
# per page: font, size, colour, x0-x1, y  → alignment, columns, margins
for s in (s for b in d[3].get_text("dict")["blocks"] for l in b.get("lines", []) for s in l["spans"]):
    print(s["font"], s["size"], f'#{s["color"]:06x}', round(s["bbox"][0]), round(s["bbox"][2]), round(s["bbox"][1]), s["text"][:50])
```

Read from it: body size and leading (difference of consecutive y), column x positions
(→ margins, gutter), right-aligned blocks (same x1, varying x0), caps labels, accent colours,
folio position (rotated text shows up as single characters stacked in y).

## Contact sheet

```python
for i in pages: d[i].get_pixmap(dpi=60).save(f"p{i}.png")
# then place them on one page with insert_image and save a single PNG to look at
```

## Font names on macOS

`system_profiler SPFontsDataType | grep -A3 "Full Name: Lipa"` → *Family* and *Style* are what
InDesign shows; PostScript name is the file/font name. Families with several optical sub-families
(e.g. Urban Grotesk LiSe/ReBo/MeBl) can map to one family with styles Light/Regular/Medium/Black.
