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
- **Review fixes before the first release:**
  - the build report printed the TOC from the flat heading list, so it nested the English
    `h2` under the German `h1` while `nav.xhtml` did not. The report now prints the same tree
    as the nav;
  - heading anchors were `sNN-h1`, `sNN-h2` … by count, so a story starting with an `h2` got
    `s03-h1`. They are now neutral: `sNN-t1`, `sNN-t2` …;
  - print presets made poor e-books (right-aligned headings, print-only fonts). The `"epub"`
    section got `align` and `styles` overrides, and both presets use them;
  - accessibility metadata is now written, computed from the content;
  - images: a minimal `@img path | alt` line. `tagged.py` is shared, so idml-publisher turns it
    into a placeholder paragraph rather than failing on an unknown style.
- **Not yet checked:** epubcheck (no Java on the development Mac) and the look in a real
  reader. Apple Books could not be inspected by the agent; open the bilingual example in
  Books, Thorium or Kobo and record what you see here.
