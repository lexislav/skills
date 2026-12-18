#!/usr/bin/env python3
"""
epub-publisher – one command for the whole pipeline. Works for any agent and by hand.

  epub_publisher.py build SOURCE [--preset NAME | --styles FILE] [--lang cs]
                    [--title T] [--author A] [--cover IMAGE] [-o OUT.epub]
        SOURCE = tagged text (.txt with @style lines) → EPUB
                 or .md / .docx / .pdf / plain .txt  → draft tagged text → EPUB (quick draft;
                 review the draft and rebuild from it for a real job)
  epub_publisher.py extract SOURCE [-o draft.txt] [--pages 1-28] [--map perex=quote]
  epub_publisher.py typo LANG "text"           show what the typography rules do (~ = nbsp, ^ = fixed)
  epub_publisher.py test [LANG…]               run all tests (or one language pack's examples)
  epub_publisher.py presets | languages        list what is available

Python 3.9+, standard library only (PDF sources need pymupdf).
"""
import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(HERE))


def styles_path(a):
    if a.styles:
        return Path(a.styles)
    p = SKILL / "presets" / a.preset / "styles.json"
    if not p.exists():
        sys.exit(f"unknown preset {a.preset!r}; available: {', '.join(presets())}")
    return p


def presets():
    return sorted(p.parent.name for p in (SKILL / "presets").glob("*/styles.json"))


def extract_args(a, out):
    return ["extract.py", str(a.source)] + (["-o", str(out)] if out else []) \
        + (["--pages", a.pages] if a.pages else []) + (["--map", a.map] if a.map else [])


def cmd_build(a):
    import tagged
    src = Path(a.source)
    out = Path(a.out or src.with_suffix(".epub"))
    text = src
    if not tagged.is_tagged(src):
        import extract
        draft = out.with_name(out.stem + ".draft.txt")
        sys.argv = extract_args(a, draft)
        extract.main()
        print(f"note: built from an automatic draft ({draft.name}); review its @tags and rebuild from it")
        text = draft
    import build_epub
    build_epub.build(str(text), str(styles_path(a)), out, a.lang, a.title, a.author, a.cover, a.book_id)


def cmd_extract(a):
    import extract
    sys.argv = extract_args(a, a.out)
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


def main():
    ap = argparse.ArgumentParser(prog="epub_publisher.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="source or tagged text → EPUB")
    b.add_argument("source")
    g = b.add_mutually_exclusive_group()
    g.add_argument("--preset", default="a4-report", help="preset name (see: presets)")
    g.add_argument("--styles", help="path to your own styles.json")
    b.add_argument("--lang", help="language code; overrides the styles file")
    b.add_argument("--title", help="book title; default: document.title, else the first h1")
    b.add_argument("--author")
    b.add_argument("--cover", help="cover image (.jpg .png .gif .svg .webp)")
    b.add_argument("--id", dest="book_id", help="identifier (e.g. urn:isbn:…); default: UUID from title + author")
    b.add_argument("-o", "--out")
    b.add_argument("--pages", help="PDF page range, e.g. 1-28")
    b.add_argument("--map", help="rename style keys from the extractor, e.g. perex=quote")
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
        extras = set(T.available())
        for c in T.languages():
            print(f"{c:6} {'+ extras' if c in extras else ''}")


if __name__ == "__main__":
    main()
