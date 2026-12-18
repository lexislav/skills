#!/usr/bin/env python3
"""
Copy the shared text core (shared/text-core/) into every skill that uses it.

  python3 tools/sync_shared.py           copy; prints what changed
  python3 tools/sync_shared.py --check   change nothing; exit 1 if any copy differs (CI runs this)

Why copies and not links: a skill folder must work on its own when it is copied into
~/.claude/skills or ~/.codex/skills, and Claude Code copies an installed plugin into its
cache, so a link to a folder outside the skill would break. So the shared files are
vendored, byte for byte, and this script plus the check keep them identical.

Edit the shared files in shared/text-core/, never the copies, then run this script.
Folders listed in SHARED are mirrored whole: a file that exists only in a skill's copy of
such a folder is removed (or reported by --check).
"""
import argparse
import filecmp
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CORE = REPO / "shared" / "text-core"
SKILLS = [
    "plugins/idml-publisher/skills/idml-publisher",
    "plugins/epub-publisher/skills/epub-publisher",
    "plugins/pdf-publisher/skills/pdf-publisher",
]
SHARED = [
    "scripts/typography.py",
    "scripts/mini_toml.py",
    "scripts/tagged.py",
    "scripts/extract.py",
    "scripts/test_languages.py",
    "tests/test_typography.py",
    "tests/test_tagged.py",
    "references/language-packs.md",
    "references/typography.md",
    "references/tagged-text.md",
    "languages/",
    "presets/",
    "examples/",
]
IGNORE = {".DS_Store", "__pycache__"}


def files(base, rel):
    """Relative paths of the files under base/rel (one file, or a folder recursively)."""
    p = base / rel
    if not rel.endswith("/"):
        return {rel} if p.is_file() else set()
    if not p.is_dir():
        return set()
    return {str(f.relative_to(base)) for f in p.rglob("*")
            if f.is_file() and not IGNORE.intersection(f.relative_to(base).parts)}


def diff(skill):
    """(missing or different, extra) relative paths for one skill."""
    changed, extra = [], []
    for rel in SHARED:
        src, dst = files(CORE, rel), files(skill, rel)
        if not src:
            sys.exit(f"shared/text-core/{rel} does not exist")
        for f in sorted(src):
            if f not in dst or not filecmp.cmp(CORE / f, skill / f, shallow=False):
                changed.append(f)
        extra += sorted(dst - src)
    return changed, extra


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="report differences, change nothing")
    a = ap.parse_args()
    bad = 0
    for s in SKILLS:
        skill = REPO / s
        if not skill.is_dir():
            sys.exit(f"skill folder missing: {s}")
        changed, extra = diff(skill)
        for f in changed:
            print(f"{'differs' if a.check else 'copied '}  {s}/{f}")
            if not a.check:
                (skill / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(CORE / f, skill / f)
        for f in extra:
            print(f"{'extra  ' if a.check else 'removed'}  {s}/{f}")
            if not a.check:
                (skill / f).unlink()
        bad += len(changed) + len(extra)
    if a.check and bad:
        print("\nThe copies differ from shared/text-core/. Edit shared/text-core/, then run "
              "python3 tools/sync_shared.py")
        return 1
    if not bad:
        print("shared files in sync")
    return 0


if __name__ == "__main__":
    sys.exit(main())
