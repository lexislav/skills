#!/usr/bin/env python3
"""
Turn a source document into a DRAFT tagged text (the input of every publisher skill).

  python3 extract.py SOURCE.pdf|.docx|.md|.txt [-o draft.txt] [--pages 1-28]

- PDF: needs PyMuPDF (pip install pymupdf). Lines broken by the PDF are rejoined into
  paragraphs; bold/italic become {b:…}/{i:…}; style keys are guessed from font size.
- DOCX: read directly (no dependencies); Word heading styles map to h1/h2/h3,
  list paragraphs to odr.
- Markdown: # / ## / ### → h1/h2/h3, "- " → odr, "1. " → cis, "> " → perex,
  **bold** / *italic* → {b:}/{i:}. Every "# " heading starts a new story; a line
  "<!-- === Name | options -->" starts one explicitly (and turns that off).
- Plain text: paragraphs are separated by blank lines; hard-wrapped lines are joined.

The draft is a starting point: review every @tag and the paragraph breaks by hand.
"""
import argparse
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET


def runs_to_markup(runs):
    """runs: [(fmt, text)] with fmt in {'', 'b', 'i', 'bi', None(=whitespace)}"""
    out = []
    for i, (f, t) in enumerate(runs):
        if f is None:   # whitespace takes the format of its neighbours if they agree
            a = next((r[0] for r in reversed(runs[:i]) if r[0] is not None), "")
            b = next((r[0] for r in runs[i + 1:] if r[0] is not None), "")
            f = a if a == b else ""
        if out and out[-1][0] == f:
            out[-1][1] += t
        else:
            out.append([f, t])
    s = ""
    for f, t in out:
        core = t.strip()
        if not core:
            s += t
            continue
        lead, trail = t[:len(t) - len(t.lstrip())], t[len(t.rstrip()):]
        if "b" in f:
            core = "{b:" + core + "}"
        elif "i" in f:
            core = "{i:" + core + "}"
        s += lead + core + trail
    return re.sub(r"\s+", " ", s).strip()


# ------------------------------------------------------------------ PDF
def extract_pdf(path, pages):
    try:
        import pymupdf
    except ImportError:
        sys.exit("PyMuPDF missing: python3 -m venv venv && venv/bin/pip install pymupdf")
    d = pymupdf.open(path)
    rng = range(len(d)) if not pages else range(pages[0] - 1, min(pages[1], len(d)))
    paras, cur = [], None

    def flush():
        nonlocal cur
        if cur and "".join(t for _, t in cur["runs"]).strip():
            paras.append(cur)
        cur = None

    for pi in rng:
        page = d[pi]
        right_edge = page.rect.width * 0.72
        lines = [l for b in page.get_text("dict")["blocks"] if b["type"] == 0 for l in b["lines"]]
        lines.sort(key=lambda l: (round(l["bbox"][1]), l["bbox"][0]))
        merged = []
        for l in lines:   # list marker and text on the same baseline → one line
            if merged and abs(merged[-1]["bbox"][1] - l["bbox"][1]) < 2:
                merged[-1]["spans"] += l["spans"]
                merged[-1]["bbox"] = (*merged[-1]["bbox"][:2], l["bbox"][2], l["bbox"][3])
            else:
                merged.append({"spans": list(l["spans"]), "bbox": l["bbox"]})
        if not merged:
            continue
        paras.append({"page": pi + 1, "marker": True})
        prev = None
        for l in merged:
            txt = "".join(s["text"] for s in l["spans"])
            if not txt.strip():
                flush(); prev = None; continue
            runs = []
            for s in l["spans"]:
                f = ("b" if "Bold" in s["font"] or s["flags"] & 16 else "") + \
                    ("i" if "Italic" in s["font"] or "Oblique" in s["font"] or s["flags"] & 2 else "")
                runs.append([None if not s["text"].strip() else f, s["text"]])
            size = round(max(s["size"] for s in l["spans"] if s["text"].strip()))
            new = cur is None
            if not new:
                ptxt = "".join(t for _, t in cur["runs"]).rstrip()
                if prev["bbox"][2] < right_edge and re.search(r"[.:!?“\")]$|Kč$", ptxt):
                    new = True                      # short line ending a sentence
                if size != cur["size"]:
                    new = True
                if re.match(r"^\s*(\d+\.\s|[-–•×▪]\s)", txt):
                    new = True                      # list item
            if new:
                flush(); cur = {"page": pi + 1, "size": size, "runs": []}
            else:
                cur["runs"].append([None, " "])
            cur["runs"] += runs
            prev = l
        flush()

    sizes = Counter()
    for p in paras:
        if "runs" in p:
            sizes[p["size"]] += sum(len(t) for _, t in p["runs"])
    body = sizes.most_common(1)[0][0] if sizes else 10
    out = []
    for p in paras:
        if p.get("marker"):
            out.append(f"\n# --- source page {p['page']}")
            continue
        text = runs_to_markup(p["runs"])
        bare = re.sub(r"\{[bi]:|\}", "", text)
        all_bold = text.startswith("{b:") and text.endswith("}") and text.count("{b:") == 1
        if p["size"] >= body + 3:
            key = "h1"
        elif p["size"] >= body + 1 and all_bold:
            key = "h2"
        elif all_bold and len(bare) < 90:
            key = "h3"
        elif re.match(r"^[-–•×▪]\s", bare):
            key, text = "odr", re.sub(r"^[-–•×▪]\s+", "", text)
        elif re.match(r"^\d+\.\s", bare) and len(bare) > 3:
            key = "cis"
        else:
            key = "text"
        if key.startswith("h"):
            text = re.sub(r"^\{b:(.*)\}$", r"\1", text)
        out.append(f"@{key} {text}")
    return out


# ------------------------------------------------------------------ DOCX
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def extract_docx(path):
    z = zipfile.ZipFile(path)
    root = ET.fromstring(z.read("word/document.xml"))
    style_names = {}
    if "word/styles.xml" in z.namelist():
        for s in ET.fromstring(z.read("word/styles.xml")).iter(W + "style"):
            n = s.find(W + "name")
            style_names[s.get(W + "styleId")] = (n.get(W + "val") if n is not None else "").lower()
    out = []
    for p in root.iter(W + "p"):
        ppr = p.find(W + "pPr")
        sid = ""
        is_list = False
        if ppr is not None:
            ps = ppr.find(W + "pStyle")
            sid = style_names.get(ps.get(W + "val"), ps.get(W + "val").lower()) if ps is not None else ""
            is_list = ppr.find(W + "numPr") is not None
        runs = []
        for r in p.iter(W + "r"):
            rpr = r.find(W + "rPr")
            f = ""
            if rpr is not None:
                b, i = rpr.find(W + "b"), rpr.find(W + "i")
                if b is not None and b.get(W + "val") not in ("0", "false"):
                    f += "b"
                if i is not None and i.get(W + "val") not in ("0", "false"):
                    f += "i"
            for node in r:
                if node.tag == W + "t":
                    t = node.text or ""
                    runs.append([None if not t.strip() else f, t])
                elif node.tag == W + "tab":
                    runs.append([None, "<tab>"])
                elif node.tag in (W + "br", W + "cr"):
                    runs.append([None, "<br>"])
        text = runs_to_markup(runs)
        if not text:
            continue
        m = re.search(r"(heading|nadpis)\s*(\d)", sid)
        if m:
            key = "h" + m.group(2)
            text = re.sub(r"^\{b:(.*)\}$", r"\1", text)
        elif sid in ("title", "název"):
            key = "h1"
        elif is_list or "list" in sid or "seznam" in sid:
            key = "odr"
        else:
            key = "text"
        out.append(f"@{key} {text}")
    return out


# ------------------------------------------------------------------ Markdown / text
def md_inline(t):
    t = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: "{b:" + (m.group(1) or m.group(2)) + "}", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?!\w)|(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?!\w)",
               lambda m: "{i:" + (m.group(1) or m.group(2)) + "}", t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", lambda m: m.group(1) if m.group(1) == m.group(2) else f"{m.group(1)} ({m.group(2)})", t)
    t = re.sub(r"`([^`]+)`", r"\1", t)
    return t


def join_lines(lines):
    out = ""
    for ln in lines:
        br = ln.endswith("  ") or ln.rstrip().endswith("\\")   # markdown hard break
        ln = ln.strip().rstrip("\\").strip() + ("<br>" if br else "")
        if out.endswith("<br>") or not out:
            out += ln
        elif re.search(r"[a-záčďéěíňóřšťúůýž]-$", out) and re.match(r"[a-záčďéěíňóřšťúůýž]", ln):
            out = out[:-1] + ln               # word hyphenated by a line break
        else:
            out += " " + ln
    out = re.sub(r"(<br>)+$", "", out)
    return re.sub(r"[ \t]+", " ", out).strip()


def extract_md(path, auto_stories=True):
    text = Path(path).read_text(encoding="utf-8")
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)      # YAML front matter
    text = re.sub(r"<!--(?!\s*===).*?-->\n?", "", text, flags=re.S)  # plain comments
    if re.search(r"<!--\s*===", text):
        auto_stories = False
    out, block, kind = [], [], None

    def flush():
        nonlocal block, kind
        if block:
            body = md_inline(join_lines(block))
            parts = body.split("<br>")
            if kind == "text" and len(parts) > 1:
                # hard line breaks would stretch a justified paragraph: one paragraph per
                # line, all but the last without space after (textr)
                out.extend([f"@textr {x.strip()}" for x in parts[:-1]] + [f"@text {parts[-1].strip()}"])
            else:
                out.append(f"@{kind} {body}")
        block, kind = [], None

    for raw in text.splitlines():
        line = raw.rstrip("\n")
        m = re.match(r"<!--\s*(===.*?)\s*-->\s*$", line.strip())
        if m:
            flush(); out += ["", m.group(1)]; continue
        if not line.strip() or re.match(r"^\s*(-{3,}|\*{3,}|_{3,})\s*$", line):
            flush(); continue
        h = re.match(r"^(#{1,6})\s+(.*?)\s*#*$", line)
        li = re.match(r"^\s*[-*+]\s+(.*)", line)
        ol = re.match(r"^\s*\d+[.)]\s+(.*)", line)
        bq = re.match(r"^\s*>\s?(.*)", line)
        if h:
            flush()
            level = min(len(h.group(1)), 3)
            if level == 1 and auto_stories:
                out += ["", f"=== {len([x for x in out if x.startswith('===')]) + 1:02d} {h.group(2)}"]
            out.append(f"@h{level} {md_inline(h.group(2))}")
        elif li or ol:
            flush(); kind = "odr" if li else "cis"; block = [(li or ol).group(1)]
        elif bq:
            if kind != "perex":
                flush(); kind = "perex"
            block.append(bq.group(1))
        else:
            if kind is None:
                kind = "text"
            block.append(line)
    flush()
    # last item of a list gets the "…k" style (space after the list), e.g. odr → odrk
    for i, x in enumerate(out):
        m = re.match(r"@(odr|cis) ", x)
        if m and not (i + 1 < len(out) and out[i + 1].startswith(f"@{m.group(1)} ")):
            out[i] = f"@{m.group(1)}k " + x[len(m.group(0)):]
    if not any(x.startswith("===") for x in out):
        out = ["=== 01 Text"] + out
    return out


def extract_txt(path):
    paras = re.split(r"\n\s*\n", Path(path).read_text(encoding="utf-8"))
    out = []
    for p in paras:
        lines = [x for x in p.splitlines() if x.strip()]
        if lines:
            out.append("@text " + join_lines(lines))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("-o", "--out")
    ap.add_argument("--pages", help="PDF page range, e.g. 1-28")
    ap.add_argument("--map", default="", help="rename style keys, e.g. perex=quote,odr=ul")
    a = ap.parse_args()
    src = Path(a.source)
    pages = tuple(int(x) for x in a.pages.split("-")) if a.pages else None
    if src.suffix.lower() == ".pdf":
        lines = extract_pdf(src, pages)
    elif src.suffix.lower() == ".docx":
        lines = extract_docx(src)
    elif src.suffix.lower() in (".md", ".markdown"):
        lines = extract_md(src)
    elif src.suffix.lower() == ".txt":
        lines = extract_txt(src)
    else:
        sys.exit("supported sources: .pdf .docx .md .txt")
    ren = dict(x.split("=", 1) for x in a.map.split(",") if "=" in x)
    if ren:
        lines = [re.sub(r"^@([\w-]+)", lambda m: "@" + ren.get(m.group(1), m.group(1)), x) for x in lines]
    head = ["# DRAFT – review every @tag, then split into stories with '=== Name | options'"]
    if not any(x.startswith("===") for x in lines):
        head.append("=== 01 Text")
    out = Path(a.out or src.with_suffix(".draft.txt"))
    out.write_text("\n".join(head + lines) + "\n", encoding="utf-8")
    print(f"{len(lines)} lines → {out}")


if __name__ == "__main__":
    main()
