# Lessons

Add an entry after each job: what worked, what the printer or the designer had to fix, and what
Typst did differently from InDesign. When a lesson repeats, turn it into a rule in SKILL.md or
the scripts.

## 2026-12 – first version (0.1), built on the examples only

No real job yet. Found while building it with Typst 0.15.1:

- **Text as string literals.** A first test with `[// …]` in markup failed: `//` starts a
  comment. All text now goes into the `.typ` as `#"…"` string literals; nothing of the source is
  ever read as markup.
- **Headings.** Typst's own heading show-set rules (bold, larger) win over set rules from
  outside the heading. The style is applied inside the heading by a show rule keyed on
  `supplement`, which also keeps the plain heading text for the TOC.
- **PDF/UA** refuses skipped heading levels (`h1` then `h3`). The semantic level is clamped to
  the previous level + 1; the look stays the style's.
- **Page padding** (`pages=N`) with `context` + `pagebreak()` inside Typst did not converge.
  It is done from Python between layout passes. An empty page needs some content (`#box()`), or
  Typst drops it before the next page set rule.
- **Columns** do not balance in Typst. A spanning heading needs the columns before it balanced;
  see design.md §5. Overflow is detected from marker positions, not guessed.
- **List markers** are end-aligned by Typst inside their box; they need an explicit
  `align(left, …)` to sit at the InDesign position.
- **URLs** – Typst breaks after `.` and `-` as well; a long URL is a row of unbreakable boxes
  with zero-width spaces only after `/`.
- **Fonts.** Fonts activated by a font manager (RightFont, Adobe Fonts) can be invisible to Typst
  until their folder is given with `--font-path`. A commercial family without an italic (Lipa
  Agate Low Nar) stops the build unless `--allow-font-fallback` is given; InDesign would show
  the same font as missing.
- **PNG previews** from `typst compile --format png` show the trim size only; to see the bleed
  and the crop marks, render the PDF itself (on macOS `sips -s format png OUT.pdf --out p1.png`
  renders page 1 with the whole MediaBox).
