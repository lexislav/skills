"""
Where fonts are, beyond the system folders – standard library only.

  user_font_paths(environ, home)       -> [(path, source)] from PDF_PUBLISHER_FONT_PATHS and
                                          the per-user config file (font_paths = [...])
  config_file(environ, home)           -> Path of the per-user config file
  family_names(path)                   -> {family names} read from a .ttf/.otf/.ttc name table
  manager_dirs(home)                   -> folders font managers keep fonts in (RightFont
                                          libraries, Adobe Fonts, FontBase), those that exist
  locate(families, dirs)               -> {family: folder holding it}, for a --font-path hint

Fonts activated by a font manager often live outside the system folders, so Typst does not
see them. The builder never adds such a folder by itself: it prints the exact --font-path
to use, and the user can put it in the per-user config so it is not repeated.
"""
import os
import struct
from pathlib import Path

ENV = "PDF_PUBLISHER_FONT_PATHS"
FONT_EXT = (".ttf", ".otf", ".ttc", ".otc")
MAX_FILES = 30000              # a safety limit for very large libraries
SKIP_DIRS = {"Library", "node_modules", "Applications", "Pictures", "Movies", "Music"}


def config_file(environ=None, home=None):
    environ = os.environ if environ is None else environ
    home = Path(home or Path.home())
    base = Path(environ["XDG_CONFIG_HOME"]) if environ.get("XDG_CONFIG_HOME") else home / ".config"
    return base / "pdf-publisher" / "config.toml"


def _toml(text):
    try:
        import tomllib
        return tomllib.loads(text)
    except ImportError:                        # Python < 3.11
        import mini_toml
        return mini_toml.loads(text)


def user_font_paths(environ=None, home=None):
    """Font folders set for this user, not in the (public) presets: the environment variable
    (separated by os.pathsep) first, then font_paths in the config file."""
    environ = os.environ if environ is None else environ
    out = []
    for p in (environ.get(ENV) or "").split(os.pathsep):
        if p.strip():
            out.append((str(Path(p.strip()).expanduser()), ENV))
    cf = config_file(environ, home)
    if cf.is_file():
        data = _toml(cf.read_text(encoding="utf-8"))
        for p in data.get("font_paths", []):
            out.append((str(Path(p).expanduser()), str(cf)))
    return out


# ---- font names

def _names_at(data, off):
    num = struct.unpack_from(">H", data, off + 4)[0]
    for i in range(num):
        tag, _, toff, _ = struct.unpack_from(">4sIII", data, off + 12 + 16 * i)
        if tag == b"name":
            return _name_table(data, toff)
    return set()


def _name_table(data, t):
    _, count, soff = struct.unpack_from(">HHH", data, t)
    names = set()
    for i in range(count):
        pid, eid, lid, nid, ln, o = struct.unpack_from(">HHHHHH", data, t + 6 + 12 * i)
        if nid not in (1, 16):                 # family, typographic family
            continue
        raw = data[t + soff + o: t + soff + o + ln]
        if pid in (0, 3):
            s = raw.decode("utf-16-be", "replace")
        elif pid == 1 and eid == 0:
            s = raw.decode("mac_roman", "replace")
        else:
            continue
        if s.strip():
            names.add(s.strip())
    return names


def family_names(path):
    """Family names (name IDs 1 and 16) of a font file; empty set if it can't be read."""
    try:
        with open(path, "rb") as f:
            data = f.read()
        if data[:4] in (b"ttcf",):
            n = struct.unpack_from(">I", data, 8)[0]
            names = set()
            for i in range(n):
                names |= _names_at(data, struct.unpack_from(">I", data, 12 + 4 * i)[0])
            return names
        if data[:4] in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
            return _names_at(data, 0)
    except (OSError, struct.error, IndexError):
        pass
    return set()


# ---- font manager folders

def _rightfont_libraries(home, depth=3):
    """*.rightfontlibrary/fonts folders up to `depth` levels below home (hidden folders,
    ~/Library and media folders are skipped, except RightFont's own Application Support)."""
    found, todo = [], [(Path(home), 0)]
    rf = Path(home) / "Library" / "Application Support" / "RightFont"
    if rf.is_dir():
        todo.append((rf, 1))
    while todo:
        d, lvl = todo.pop()
        try:
            entries = list(os.scandir(d))
        except OSError:
            continue
        for e in entries:
            if not e.is_dir(follow_symlinks=False) or e.name.startswith("."):
                continue
            if e.name.endswith(".rightfontlibrary"):
                f = Path(e.path) / "fonts"
                found.append(f if f.is_dir() else Path(e.path))
            elif lvl + 1 < depth and e.name not in SKIP_DIRS:
                todo.append((Path(e.path), lvl + 1))
    return sorted(found)


def manager_dirs(home=None):
    home = Path(home or Path.home())
    dirs = _rightfont_libraries(home)
    for p in (home / "Library/Application Support/Adobe/CoreSync/plugins/livetype",   # Adobe Fonts
              home / "FontBase",
              home / "Library/Application Support/FontBase",
              home / ".local/share/fonts",
              home / "AppData/Local/Microsoft/Windows/Fonts"):
        if p.is_dir():
            dirs.append(p)
    return dirs


def locate(families, dirs, max_files=MAX_FILES):
    """{family (as asked): folder holding it} – the deepest folder that contains every file
    of that family found (its cuts may sit in sibling folders). Hidden files count (Adobe
    Fonts stores them as hidden .otf files)."""
    want = {f.lower(): f for f in families}
    roots, seen = {}, 0
    for top in dirs:
        for root, subdirs, files in os.walk(top):
            subdirs.sort()
            for name in sorted(files):
                if not name.lower().endswith(FONT_EXT):
                    continue
                seen += 1
                if seen > max_files:
                    break
                for fam in family_names(os.path.join(root, name)):
                    if fam.lower() in want:
                        roots.setdefault(want[fam.lower()], {}).setdefault(str(top), set()).add(root)
    found = {}
    for fam, by_top in roots.items():
        top, folders = next(iter(by_top.items()))      # the first manager folder that has it
        found[fam] = os.path.commonpath(sorted(folders))
    return found
