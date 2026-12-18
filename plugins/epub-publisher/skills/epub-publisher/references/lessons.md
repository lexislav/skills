# Lessons

Add an entry after each job: what worked, what a reader showed differently, what had to be
fixed. When a lesson repeats, turn it into a rule in SKILL.md or the scripts.

## 2026-12 – first version (0.1)

- **One source, two outputs.** The EPUB reads the same tagged text and styles file as
  idml-publisher. The reader, the inline-tag parser and the balance/no-runts decision moved
  to a shared `tagged.py`, so both outputs get the same characters and the same style
  semantics. The IDML output stayed byte-identical after the move (checked on all examples).
- **Shared code is vendored.** A skill folder must work on its own (copied into
  `~/.codex/skills`, or into Claude Code's plugin cache), so links to a folder outside it
  would break. The canonical files live in `shared/text-core/`; `tools/sync_shared.py` copies
  them and `--check` fails CI when a copy drifts.
- **Python's `\s` matches U+00A0.** Collapsing whitespace with `\s+` for the table of contents
  silently removed the no-break spaces the typography had just added. Use an explicit class
  (`[ \t\n ]+`).
- **An `h2` must not nest under the `h1` of the previous story** (the bilingual example's
  English summary has only an `h2`). Nesting is limited to one story file.
- **List items based on a list style** (`odrk` based on `odr`) are list items too: the list
  property is read through `based`, also for the balance decision.
- **Not yet checked:** epubcheck (no Java on the development Mac) and the look in a real
  reader. Apple Books could not be inspected by the agent; open the bilingual example in
  Books, Thorium or Kobo and record what you see here.
