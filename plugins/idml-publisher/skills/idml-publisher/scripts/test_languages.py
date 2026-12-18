#!/usr/bin/env python3
"""
Run every example in the language packs as a test.

  python3 test_languages.py          # all packs
  python3 test_languages.py cs sk    # selected packs

Exit code 1 when any example fails. Run it after adding or changing a rule:
a new rule must not break the examples of the old ones.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import typography  # noqa: E402


def main(codes):
    codes = codes or typography.available()
    total_fail = 0
    for code in codes:
        try:
            pack = typography.load(code)
        except Exception as e:  # bad TOML or regex
            print(f"[{code}] LOAD ERROR: {e}")
            total_fail += 1
            continue
        if pack.path is None:
            print(f"[{code}] no rules.toml")
            total_fail += 1
            continue
        n = sum(len(r.get("examples", [])) + len(r.get("counter", []))
                for r in pack.normalize_rules + pack.rules + pack.nobreak + pack.checks + ([pack.url] if pack.url else []))
        fails = pack.test()
        print(f"[{code}] {pack.name}: {n - len(fails)}/{n} examples pass")
        for f in fails:
            print("   FAIL", f)
        total_fail += len(fails)
    return 1 if total_fail else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
