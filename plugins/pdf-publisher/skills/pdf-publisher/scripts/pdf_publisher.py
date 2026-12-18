#!/usr/bin/env python3
"""
pdf-publisher – tagged text (the same as idml-publisher's) → a finished PDF, print or screen.

  pdf_publisher.py build SOURCE [--preset NAME | --styles FILE] [--lang cs] --target print|screen
                   [--bleed 3] [--marks] [--icc PROFILE.icc --output-condition FOGRA39]
                   [--font-path DIR] [--font-map "Georgia=Libertinus Serif"] [--allow-font-fallback]
                   [--title T] [--author A] [--png] -o OUT.pdf
        SOURCE = tagged text, or .md / .docx / .pdf / plain .txt (→ automatic draft first)
  pdf_publisher.py typ SOURCE … -o OUT.typ     write only the Typst source (no Typst needed)
  pdf_publisher.py extract SOURCE [-o draft.txt] [--pages 1-28] [--map perex=quote]
  pdf_publisher.py typo LANG "text"            what the typography rules do (~ = nbsp, ^ = fixed)
  pdf_publisher.py test [LANG…]                all tests (or one language pack's examples)
  pdf_publisher.py presets | languages

Python 3.9+, standard library only. Typst ≥ 0.15 (an external program) makes the PDF; without
it `build` still writes OUT.typ and prints how to install Typst (exit code 3).
Writes OUT.pdf, OUT.typ and OUT_report.txt.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(HERE))

import build_typ  # noqa: E402
import engine  # noqa: E402
import fontfind  # noqa: E402
import pdfbox  # noqa: E402
import tagged  # noqa: E402

MM = 72 / 25.4


def presets():
    return sorted(p.parent.name for p in (SKILL / "presets").glob("*/styles.json"))


def styles_path(a):
    if a.styles:
        return Path(a.styles)
    p = SKILL / "presets" / a.preset / "styles.json"
    if not p.exists():
        sys.exit(f"unknown preset {a.preset!r}; available: {', '.join(presets())}")
    return p


def source_text(a, out):
    src = Path(a.source)
    if tagged.is_tagged(src):
        return src
    import extract
    draft = out.with_name(out.stem + ".draft.txt")
    sys.argv = ["extract.py", str(src), "-o", str(draft)] + (["--pages", a.pages] if a.pages else []) \
        + (["--map", a.map] if a.map else [])
    extract.main()
    print(f"note: built from an automatic draft ({draft.name}); review its @tags and rebuild from it")
    return draft


def make_job(a, cfg, text, image_dir=None):
    fmap = dict(x.split("=", 1) for x in (a.font_map or []))
    return build_typ.Job(cfg, target=a.target, lang=a.lang, bleed_mm=a.bleed, marks=a.marks,
                         base=text.parent, title=a.title, author=a.author, font_map=fmap,
                         image_dir=image_dir)


def load(a, out):
    text = source_text(a, out)
    cfg = json.loads(styles_path(a).read_text(encoding="utf-8"))
    stories = tagged.read(text, cfg["paragraph_styles"], cfg.get("aliases", {}))
    return text, cfg, stories


def cmd_typ(a):
    out = Path(a.out or Path(a.source).with_suffix(".typ"))
    text, cfg, stories = load(a, out)
    job = make_job(a, cfg, text)
    out.write_text(job.typ(stories), encoding="utf-8")
    print(f"→ {out}")
    for w in job.warnings:
        print("warning:", w)


def font_paths(a, cfg):
    """--font-path, then the styles' "pdf.font_paths", then this user's own folders
    (PDF_PUBLISHER_FONT_PATHS and ~/.config/pdf-publisher/config.toml) – machine paths
    belong there, not in a shared preset."""
    paths = list(a.font_path or [])
    paths += cfg.get("pdf", {}).get("font_paths", [])
    paths += [p for p, _ in fontfind.user_font_paths()]
    out = []
    for p in paths:
        p = str(Path(p).expanduser())
        if p not in out:
            out.append(p)
    return out


def font_path_hint(missing, home=None):
    """Lines suggesting --font-path for missing families found in a font manager's folder."""
    found = fontfind.locate(missing, fontfind.manager_dirs(home)) if missing else {}
    if not found:
        return []
    lines = ["", "Found in a font manager's folder (not added automatically):"]
    for fam, folder in sorted(found.items()):
        lines.append(f'  {fam}: --font-path "{folder}"')
    cf = fontfind.config_file()
    lines.append(f"To use them every time, list the folders in {cf}:")
    lines.append("  font_paths = [" + ", ".join(f'"{f}"' for f in sorted(set(found.values()))) + "]")
    lines.append(f"(or in the environment variable {fontfind.ENV}, separated by '{os.pathsep}')")
    return lines


def cmd_build(a):
    out = Path(a.out or Path(a.source).with_suffix(".pdf"))
    typ_path = out.with_suffix(".typ")
    text, cfg, stories = load(a, out)
    tmp = tempfile.mkdtemp(prefix="pdfpub-")
    job = make_job(a, cfg, text, image_dir=Path(tmp) / "images")
    src = job.typ([dict(s) for s in stories])
    typ_path.write_text(src, encoding="utf-8")
    exe = engine.find()
    if not exe:
        print(f"→ {typ_path} (Typst source written)\n")
        print(engine.install_help())
        sys.exit(3)
    ver = engine.version(exe)
    if ver and ver < engine.MIN_VERSION:
        print(engine.install_help())
        sys.exit(f"Typst {'.'.join(map(str, ver))} is too old")
    fps = font_paths(a, cfg)
    available = engine.fonts(exe, fps)
    errors, font_warn = engine.check_fonts(job.fonts_needed, available, a.allow_font_fallback)
    if errors:
        print("\n".join("error: " + e for e in errors))
        have = {k.lower() for k in available}
        missing = sorted({f for f, _, _ in job.fonts_needed if f.lower() not in have})
        for line in font_path_hint(missing):
            print(line)
        print("\nFix: install the font, point to its folder with --font-path DIR (fonts from a font "
              "manager often live outside the system folders), map it with --font-map \"Family=Other\", "
              "or give the character style a \"font\" that has the variant. "
              "--allow-font-fallback accepts the nearest variant (listed in the report).")
        sys.exit(2)

    # layout passes: pad stories shorter than their pages=N, and give balanced column runs
    # that overflow one more line, until nothing changes (each pass is one Typst layout)
    pad, extra = {}, {}
    for attempt in range(8):
        starts, total, over, diag = engine.layout_facts(exe, typ_path, fps)
        if starts is None:
            print(diag)
            sys.exit(f"Typst could not lay out {typ_path}")
        new_pad = {}
        for i, st in enumerate(stories):
            want = int(st["opts"].get("pages", 0) or 0)
            end = (starts[i + 1]["page"] - 1) if i + 1 < len(starts) else total
            got = end - starts[i]["page"] + 1 - pad.get(i, 0)
            if want > got:
                new_pad[i] = want - got
        for rid in over:
            extra[rid] = extra.get(rid, 0) + 1
        if new_pad == pad and not over:
            break
        pad = new_pad
        job = make_job(a, cfg, text, image_dir=Path(tmp) / "images")
        job.pad, job.extra = pad, dict(extra)
        typ_path.write_text(job.typ([dict(s) for s in stories]), encoding="utf-8")
    else:
        print("warning: the layout did not settle after 8 passes; check the balanced columns")

    # pass 2: the PDF, with the strictest standard that works
    raw = Path(tmp) / "raw.pdf"
    chain = [["a-2a", "ua-1"], ["ua-1"], []] if a.target == "screen" else [[]]
    reasons, std = [], []
    for std in chain:
        ok, diag = engine.compile_pdf(exe, typ_path, raw, std, fps)
        if ok:
            break
        reasons.append(f"{'+'.join(std) or 'plain'}: {first_error(diag)}")
    else:
        print(diag)
        sys.exit("Typst failed; see the messages above")
    data = raw.read_bytes()
    if a.target == "print":
        icc = Path(a.icc).read_bytes() if a.icc else None
        data = pdfbox.add_bleed_box(data, job.bleed, icc, a.output_condition)
    out.write_bytes(data)
    report = make_report(a, job, stories, starts, total, data, std, reasons, diag, font_warn, ver)
    rp = out.with_name(out.stem + "_report.txt")
    rp.write_text(report, encoding="utf-8")
    print(report)
    if a.png:
        d = out.with_name(out.stem + "_pages")
        d.mkdir(exist_ok=True)
        engine.render_png(exe, typ_path, d / "p{0p}.png", ppi=a.png_ppi, font_paths=fps)
        print(f"→ {d}/ (PNG previews)")
    print(f"→ {out}\n→ {typ_path}\n→ {rp}")


def first_error(diag):
    for line in diag.splitlines():
        if line.startswith("error"):
            return line[6:].strip()
    return diag.splitlines()[0] if diag else "?"


def make_report(a, job, stories, starts, total, data, std, reasons, diag, font_warn, ver):
    info = pdfbox.inspect(data)
    L = [f"Target: {a.target}   Typst {'.'.join(map(str, ver or ())) or '?'}",
         f"Pages: {len(info['pages'])}   stories: {len(stories)}"]
    for i, st in enumerate(stories):
        s = starts[i]["page"]
        e = (starts[i + 1]["page"] - 1) if i + 1 < len(starts) else total
        want = st["opts"].get("pages")
        grew = f"  (asked for {want}, grew to {e - s + 1})" if want and e - s + 1 > int(want) else ""
        pad = f"  (+{job.pad[i]} empty to reach pages={want})" if i in job.pad else ""
        L.append(f"  p. {s:>3}–{e:<3} {st['name']}{grew}{pad}")
    p0 = info["pages"][0]
    L += ["", "Page boxes (page 1, mm):"]
    for k in ("MediaBox", "BleedBox", "TrimBox"):
        if k in p0:
            b = p0[k]
            L.append(f"  {k:9} {pdfbox.mm(b[2] - b[0]):7.2f} × {pdfbox.mm(b[3] - b[1]):7.2f}"
                     f"   at {pdfbox.mm(b[0]):.2f}, {pdfbox.mm(b[1]):.2f}")
    if a.target == "print":
        L.append(f"  bleed {job.bleed / MM:.2f} mm" + (", crop marks in the slug" if job.marks else ", no marks"))
    L += ["", "Standard: " + ("PDF/" + " + PDF/".join(s.upper() for s in std) if std else "PDF 1.7, tagged")
          + ("" if info["tagged"] else " (untagged)")]
    for r in reasons:
        L.append(f"  not reached – {r}")
    L.append(f"  title: {info['title']!s}   language: {info['lang'].decode() if isinstance(info['lang'], bytes) else info['lang']}"
             f"   bookmarks: {info['bookmarks']}   links: {len(info['links'])}")
    L += ["", "Fonts embedded:"]
    wanted = {f.lower().replace(" ", "") for f, _, _ in job.fonts_needed}
    for name, emb in sorted(info["fonts"].items()):
        base = name.split("+", 1)[-1].replace("-Identity-H", "")
        subset = "+" in name
        flag = "" if emb else "   NOT EMBEDDED"
        fam_ok = any(base.lower().replace("-", "").startswith(w[:6]) for w in wanted)
        extra = "" if fam_ok else "   ← not asked for: a glyph fell back to this font"
        L.append(f"  {base}{' (subset)' if subset else ''}{flag}{extra}")
    for w in font_warn:
        L.append("  ! " + w)
    ops = info["color_ops"]
    L += ["", "Colour spaces of text and vector colours (number of colour settings):"]
    L += [f"  {k}: {v}" for k, v in sorted(ops.items())] or ["  none"]
    other = sorted(k for k in ops if k != "CMYK")
    if a.target == "print" and other:
        L.append("  ! not CMYK in a print PDF: " + ", ".join(other) + " – check the source of these "
                 "colours (a Separation is a spot colour: fine only if the printer expects it)")
    if info["xobject_spaces"]:
        L.append("  images: " + ", ".join(info["xobject_spaces"]))
    if a.target == "print":
        L.append("  output intent: " + ("embedded (" + (a.output_condition or "Custom") + ")" if info["output_intents"]
                                       else "none – PDF/X and printer profile are not guaranteed (see design.md §4)"))
    if job.images:
        L += ["", "Images:"]
        for im in job.images:
            L.append(f"  {Path(im['file']).name}: {im['width']}×{im['height']} px {im['space']}, "
                     f"placed {im['placed_w_mm']} mm wide → {im['ppi']} ppi"
                     + (f"   ! {im['warn']}" if im.get("warn") else "") + (f"   ({im['note']})" if im.get("note") else ""))
    if job.left_out:
        L += ["", f"Left out of the PDF ({len(job.left_out)}; designer notes, or styles with \"pdf\": false):"]
        L += [f"  {x}" for x in job.left_out]
    if job.notes_to_designer:
        L += ["", f"! {job.notes_to_designer} designer note(s) (@pokyn…) are in the PDF (\"pdf\": true) – remove them before release"]
    if job.warnings:
        L += ["", "Style warnings:"] + [f"  {w}" for w in job.warnings]
    L += ["", "Typography leftovers:"] + ([f"  {x}" for x in job.leftovers] or ["  none"])
    warn = [x for x in diag.splitlines() if x.startswith("warning")]
    L += ["", "Typst warnings:"] + ([f"  {x}" for x in warn] or ["  none"])
    L += ["", "Not checked by this tool: PDF/X conformance and printer preflight, hyphenation minimums, "
          "overset (text always flows on; see story page counts above)."]
    return "\n".join(L) + "\n"


def cmd_extract(a):
    import extract
    sys.argv = ["extract.py", a.source] + (["-o", a.out] if a.out else []) \
        + (["--pages", a.pages] if a.pages else []) + (["--map", a.map] if a.map else [])
    extract.main()


def cmd_typo(a):
    import typography as T
    pk = T.load(a.lang)
    if not pk.active:
        sys.exit(f"no typography rules for {a.lang!r}; languages: {', '.join(T.languages())}")
    t, spans = pk.apply(pk.normalize(" ".join(a.text)))
    print(T.show(t))
    for x, y, k in spans:
        print(f"  {k}: {T.show(t[x:y])}")
    for n in pk.leftovers(t):
        print("  !", n)


def cmd_test(a):
    if a.langs:
        return subprocess.call([sys.executable, str(HERE / "test_languages.py"), *a.langs])
    return subprocess.call([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=SKILL)


def add_build_args(p):
    p.add_argument("source")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--preset", default="a4-report", help="preset name (see: presets)")
    g.add_argument("--styles", help="path to your own styles.json")
    p.add_argument("--lang", help="language code; overrides the styles file")
    p.add_argument("--target", choices=("print", "screen"), default="print")
    p.add_argument("--bleed", type=float, help="bleed in mm (default: document.bleed_mm, or 3)")
    p.add_argument("--marks", action="store_true", help="crop marks in the slug (print)")
    p.add_argument("--icc", help="ICC profile to embed as output intent (print)")
    p.add_argument("--output-condition", help='e.g. "FOGRA39" (with --icc)')
    p.add_argument("--font-path", action="append", help="extra font folder (repeatable)")
    p.add_argument("--font-map", action="append", help='"Family=Replacement" (repeatable)')
    p.add_argument("--allow-font-fallback", action="store_true",
                   help="accept the nearest weight/style when a variant is missing (reported)")
    p.add_argument("--title")
    p.add_argument("--author")
    p.add_argument("-o", "--out")
    p.add_argument("--pages", help="PDF source page range for extraction, e.g. 1-28")
    p.add_argument("--map", help="rename style keys from the extractor, e.g. perex=quote")
    p.add_argument("--png", action="store_true", help="also render PNG previews of every page")
    p.add_argument("--png-ppi", type=int, default=60)


def main():
    ap = argparse.ArgumentParser(prog="pdf_publisher.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    add_build_args(sub.add_parser("build", help="source or tagged text → PDF"))
    add_build_args(sub.add_parser("typ", help="source or tagged text → Typst source only"))
    e = sub.add_parser("extract", help="source → draft tagged text")
    e.add_argument("source")
    e.add_argument("-o", "--out")
    e.add_argument("--pages")
    e.add_argument("--map")
    t = sub.add_parser("typo", help="show the typography rules on a text")
    t.add_argument("lang")
    t.add_argument("text", nargs="+")
    s = sub.add_parser("test", help="run the tests")
    s.add_argument("langs", nargs="*")
    sub.add_parser("presets", help="list presets")
    sub.add_parser("languages", help="list languages")
    a = ap.parse_args()
    if a.cmd == "build":
        cmd_build(a)
    elif a.cmd == "typ":
        cmd_typ(a)
    elif a.cmd == "extract":
        cmd_extract(a)
    elif a.cmd == "typo":
        cmd_typo(a)
    elif a.cmd == "test":
        sys.exit(cmd_test(a))
    elif a.cmd == "presets":
        print("\n".join(presets()))
    elif a.cmd == "languages":
        import typography as T
        for c in T.languages():
            print(c)


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    main()
