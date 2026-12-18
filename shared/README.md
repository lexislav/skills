# Shared text core

The pieces every publisher skill needs, kept here once:

| File | What it is |
|---|---|
| `scripts/typography.py` | the typography engine (common rules + language extras) |
| `scripts/tagged.py` | the tagged-text reader, inline tags → runs, the balance / no-runts decision |
| `scripts/extract.py` | PDF / DOCX / Markdown / text → draft tagged text |
| `scripts/mini_toml.py` | TOML reader for Python < 3.11 |
| `scripts/test_languages.py`, `tests/test_typography.py`, `tests/test_tagged.py` | their tests |
| `languages/` | `languages.toml` (17 languages) and the extras packs (`cs/rules.toml`) |
| `presets/`, `examples/` | styles files and fictional sample texts used by every output |
| `references/language-packs.md` | the rule file format |
| `references/typography.md` | what the language rules do, balanced text in each output, what to check by eye |
| `references/tagged-text.md` | the text.txt and styles.json format every skill reads; each skill keeps only its own additions |

## Why copies

A skill folder has to work on its own: an agent loads it from `~/.claude/skills`,
`~/.codex/skills` and so on, and Claude Code copies an installed plugin into its cache. A
link or a relative import pointing outside the skill folder would break in all of those
places. So the shared files are **vendored**: copied byte for byte into each skill that uses
them.

Two other options were weighed:

- *A shared folder the skills refer to* – breaks as soon as a skill is copied alone.
- *A common Python package* – needs `pip install`, which the skills avoid (standard library
  only, so a bare `/usr/bin/python3` works).

## How to change a shared file

1. Edit it here, in `shared/text-core/` – never the copy inside a skill.
2. Run `python3 tools/sync_shared.py`. It copies the changes into every skill listed in the
   script, and removes files that no longer exist here from the shared folders.
3. Run both skills' tests.

CI runs `python3 tools/sync_shared.py --check`, which fails when any copy differs. A new skill
that uses the core is added to `SKILLS` in `tools/sync_shared.py`.
