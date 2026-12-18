"""
The Typst engine as an external program: find it, list its fonts, compile, query.

  find()                          -> path to typst or None
  install_help()                  -> exact install instructions for this system
  fonts(font_paths)               -> {family: {(weight, italic), …}}
  check_fonts(needed, fonts, allow_fallback) -> (errors, warnings)
  compile_pdf(typ, out, standards, font_paths) -> (ok, diagnostics)
  layout_facts(typ, font_paths)   -> story starts, last page, overflowing balanced runs
"""
import json
import os
import platform
import re
import shutil
import subprocess

MIN_VERSION = (0, 15, 0)        # page(bleed:) and the PDF/UA-1 export the generator uses


def find():
    env = os.environ.get("TYPST")
    if env:
        return env if os.path.isfile(env) else None
    return shutil.which("typst")


def version(exe):
    r = subprocess.run([exe, "--version"], capture_output=True, text=True)
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", r.stdout)
    return tuple(int(x) for x in m.groups()) if m else None


def install_help():
    s = platform.system()
    lines = ["Typst is not installed (needed to turn the .typ source into a PDF)."]
    if s == "Darwin":
        lines.append("  macOS:   brew install typst")
    elif s == "Windows":
        lines.append("  Windows: winget install --id Typst.Typst")
    else:
        lines.append("  Linux:   download typst-x86_64-unknown-linux-musl.tar.xz (or -aarch64-) from")
        lines.append("           https://github.com/typst/typst/releases/latest, unpack, put `typst` on PATH")
    lines.append("  any OS with Rust: cargo install --locked typst-cli")
    lines.append(f"  version {'.'.join(map(str, MIN_VERSION))} or newer; or set TYPST=/path/to/typst")
    return "\n".join(lines)


def _font_args(font_paths):
    out = []
    for p in font_paths or ():
        out += ["--font-path", str(p)]
    return out


def fonts(exe, font_paths=()):
    r = subprocess.run([exe, "fonts", "--variants", *_font_args(font_paths)], capture_output=True, text=True)
    fams, cur = {}, None
    for line in r.stdout.splitlines():
        if line and not line[0].isspace() and not line.startswith(("├", "└", "│")):
            cur = line.strip()
            fams.setdefault(cur, set())
            continue
        m = re.search(r"Style: (\w+), Weight: (\d+)", line)
        if m and cur:
            fams[cur].add((int(m.group(2)), m.group(1) != "Normal"))
    return fams


def check_fonts(needed, available, allow_fallback=False):
    """needed = {(family, weight, italic): {"line": first use, "styles": [labels]}} (a plain
    string is accepted as the first use). A missing family is always an error; a missing
    weight/style is an error unless allow_fallback (then a warning). Messages name the styles."""
    errors, warnings = [], []
    lower = {k.lower(): k for k in available}
    for (fam, w, it), where in sorted(needed.items(), key=lambda x: (x[0][0], x[0][1], x[0][2])):
        real = lower.get(fam.lower())
        if isinstance(where, dict):
            styles = ", ".join(where.get("styles", [])) or "?"
            label = f"{fam} {w}{' italic' if it else ''} (asked for by {styles}; first used: {where['line']})"
        else:
            label = f"{fam} {w}{' italic' if it else ''} (first used: {where})"
        if real is None:
            close = [k for k in available if fam.split()[0].lower() in k.lower()][:5]
            errors.append(f"font family not found: {label}" + (f"; similar: {', '.join(close)}" if close else ""))
            continue
        if (w, it) not in available[real]:
            have = ", ".join(f"{a}{' italic' if b else ''}" for a, b in sorted(available[real]))
            msg = f"font variant not found: {label}; {real} has: {have}"
            (warnings if allow_fallback else errors).append(msg + (" – Typst uses the nearest" if allow_fallback else ""))
    return errors, warnings


def compile_pdf(exe, typ, out, standards=(), font_paths=(), extra=()):
    cmd = [exe, "compile", "--root", "/", *_font_args(font_paths), *extra]
    if standards:
        cmd += ["--pdf-standard", ",".join(standards)]
    cmd += [str(typ), str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode == 0, (r.stderr or "").strip()


def render_png(exe, typ, pattern, ppi=60, pages=None, font_paths=()):
    cmd = [exe, "compile", "--root", "/", *_font_args(font_paths), "--format", "png", "--ppi", str(ppi)]
    if pages:
        cmd += ["--pages", pages]
    r = subprocess.run(cmd + [str(typ), str(pattern)], capture_output=True, text=True)
    return r.returncode == 0, (r.stderr or "").strip()


def layout_facts(exe, typ, font_paths=()):
    """Lay the document out once and read the generator's markers: where each story starts,
    the last page, and which balanced column runs overflow their block.
    Returns (starts, total, overflowing_run_ids, diagnostics); starts is None on failure."""
    expr = ("(stories: query(<pp-story>).map(it => it.value), "
            "ins: query(<pp-run-in>).map(it => (it.value, it.location().position())), "
            "outs: query(<pp-run-out>).map(it => (it.value, it.location().position())))")
    r = subprocess.run([exe, "eval", "--root", "/", *_font_args(font_paths), expr, "--in", str(typ)],
                       capture_output=True, text=True)
    if r.returncode:
        return None, None, None, r.stderr.strip()
    facts = json.loads(r.stdout)
    marks = facts["stories"]
    outs = {k: v for k, v in facts["outs"]}
    over = []
    for rid, pos in facts["ins"]:
        o = outs.get(rid)
        if o and pos["page"] == o["page"] and _pt(pos["y"]) > _pt(o["y"]) + 0.5:
            over.append(rid)
    # the generator ends the document with an end marker (story 0) on the last page
    return [m for m in marks if m["story"]], marks[-1]["page"], over, r.stderr.strip()


def _pt(v):
    return float(str(v).replace("pt", ""))
