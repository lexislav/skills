#!/usr/bin/env python3
"""
idml-publisher – one command for the whole pipeline. Works for any agent and by hand.

  idml_publisher.py build SOURCE [--preset NAME | --styles FILE] [--lang cs] [-o OUT.idml]
        SOURCE = tagged text (.txt with @style lines) → IDML
                 or .md / .docx / .pdf / plain .txt  → draft tagged text → IDML (quick draft;
                 review the draft and rebuild from it for a real job)
  idml_publisher.py extract SOURCE [-o draft.txt] [--pages 1-28] [--map perex=quote]
  idml_publisher.py typo LANG "text"           show what the typography rules do (~ = nbsp, ^ = fixed)
  idml_publisher.py test [LANG…]               run all tests (or one language pack's examples)
  idml_publisher.py presets | languages        list what is available

Python 3.9+, standard library only (PDF sources need pymupdf).
"""
import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(HERE))


def is_tagged(path):
    if path.suffix.lower() != ".txt":
        return False
    lines = [x for x in path.read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")]
    return bool(lines) and all(x.startswith(("@", "=== ")) for x in lines)


def styles_path(a):
    if a.styles:
        return Path(a.styles)
    p = SKILL / "presets" / a.preset / "styles.json"
    if not p.exists():
        sys.exit(f"unknown preset {a.preset!r}; available: {', '.join(presets())}")
    return p


def presets():
    return sorted(p.parent.name for p in (SKILL / "presets").glob("*/styles.json"))


def cmd_build(a):
    src = Path(a.source)
    out = Path(a.out or src.with_suffix(".idml"))
    text = src
    if not is_tagged(src):
        import extract
        draft = out.with_name(out.stem + ".draft.txt")
        sys.argv = ["extract.py", str(src), "-o", str(draft)] + (["--pages", a.pages] if a.pages else []) \
            + (["--map", a.map] if a.map else [])
        extract.main()
        print(f"note: built from an automatic draft ({draft.name}); review its @tags and rebuild from it")
        text = draft
    import build_idml
    build_idml.build(str(text), str(styles_path(a)), out, a.lang)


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


def main():
    ap = argparse.ArgumentParser(prog="idml_publisher.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="source or tagged text → IDML")
    b.add_argument("source")
    g = b.add_mutually_exclusive_group()
    g.add_argument("--preset", default="a4-report", help="preset name (see: presets)")
    g.add_argument("--styles", help="path to your own styles.json")
    b.add_argument("--lang", help="language code; overrides the styles file")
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
            pk = T.load(c)
            print(f"{c:6} {pk.indesign_language:28} {'+ extras' if c in extras else ''}")


if __name__ == "__main__":
    main()
