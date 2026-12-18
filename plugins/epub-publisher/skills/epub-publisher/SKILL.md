---
name: epub-publisher
description: Turn PDF, DOCX, Markdown, plain text or the tagged text of idml-publisher into a valid EPUB 3 e-book – one chapter per story, table of contents from the headings, CSS generated from the same styles.json, balanced headings, and typography for the language done with no-break characters (quotes, dashes, numbers with units, dates; 17 languages, detailed Czech rules; bilingual books). Use when an e-book, EPUB or reflowable digital edition is wanted from source text or from a layout job's text.
---

# EPUB publisher

Source text in, EPUB 3 out. The text is the same tagged text that idml-publisher builds an
InDesign file from, so a printed report and its e-book come from one reviewed source, with the
same language typography.

```
SOURCE (pdf/docx/md/txt) ─extract.py─▶ draft.txt ─(you edit)─▶ text.txt ─┐
preset / styles.json of the print job ───────────────────────────────────┼─build_epub.py─▶ OUT.epub + OUT_report.txt
languages/<code>/rules.toml ─────────────────────────────────────────────┘
```

`SKILL_DIR` below = the folder that contains this file. Everything runs through one command
(Python 3.9+, standard library only; PDF sources also need `pymupdf`):

```
python3 "$SKILL_DIR/scripts/epub_publisher.py" build SOURCE --preset a4-report --lang cs -o OUT.epub
python3 "$SKILL_DIR/scripts/epub_publisher.py" build text.txt --styles styles.json --title "…" --author "…" --cover cover.jpg -o OUT.epub
python3 "$SKILL_DIR/scripts/epub_publisher.py" extract SOURCE -o draft.txt
python3 "$SKILL_DIR/scripts/epub_publisher.py" typo cs "text to try"
python3 "$SKILL_DIR/scripts/epub_publisher.py" test
python3 "$SKILL_DIR/scripts/epub_publisher.py" presets | languages
```

`build` accepts reviewed tagged text, or a raw source for a quick draft. For a real job,
extract first, review the draft, then build from it. The scripts do the typography, the CSS
and the EPUB; your part is the judgment: structure, style choices, metadata, and reporting
changes.

## Workflow

1. **Text.** If the job already has a reviewed `text.txt` (for example from idml-publisher),
   use it as it is. Otherwise extract: `epub_publisher.py extract SOURCE -o draft.txt`
   (`--pages 1-28` for PDF; `--map perex=quote` to rename style keys). PDF needs PyMuPDF; if it
   is missing, make a virtual environment in a temporary folder
   (`python3 -m venv venv && venv/bin/pip install pymupdf`) and run with `venv/bin/python3`.
2. **Review the tags** (syntax: `references/tagged-text.md`).
   - One `=== Story` per chapter: each story becomes one XHTML file, a new page in the reader.
   - Give every paragraph a style key by its meaning. `h1` and `h2` make the table of contents.
   - A story in another language: `=== Name | lang=de`.
   - An image: `@img path | alt text`, optionally followed by a `@foto` caption. Always
     write the alt text (what the image shows); ask the user when you can't tell.
     Only images placed this way and the cover are supported – no tables or floats.
   - Fix only obvious typos. **List every editorial change** for the user.
3. **Styles.** Use the print job's `styles.json` if there is one, so the e-book looks related
   to the print. Otherwise copy the closest preset. EPUB-only settings go in an `"epub"`
   section: font stacks, `"align": {"RightAlign": "LeftAlign"}` and per-style overrides for
   print styles that read badly on a screen, accessibility metadata, extra CSS
   (`references/epub.md`).
   - Designer notes (`pokyn`), a printed table of contents (`toc1`, `toc2`) and folios are left
     out of the EPUB; set `"epub": true` on a style to keep it.
4. **Metadata.** Ask for the title, author and a cover image if the user has them. Without
   `--title` the first `h1` is the title. The identifier is derived from title + author, so a
   rebuild stays the same book in the reader; pass `--id urn:isbn:…` when there is an ISBN.
5. **Build**: `epub_publisher.py build text.txt --styles styles.json -o OUT.epub [--lang cs]`.
   Read the report: stories with their language, the table of contents (as in the nav),
   images, left-out paragraphs, style warnings (missing alt text), typography leftovers.
6. **Verify** (next section). Fix, rebuild, re-check.
7. **Report** to the user: where the file is, the table of contents, the languages, what was
   left out, the full list of text changes, and what was *not* verified.

## Verification

Use whatever your environment offers, and tell the user what was checked and what was not.

- **Always:** `epub_publisher.py test` passes. It builds the examples and checks the package
  (mimetype first and uncompressed, container, manifest), that every XHTML/OPF/NCX part is
  well-formed XML, the navigation, the `lang` attributes and the CSS classes.
- **If `epubcheck` is installed** (on the PATH, or a jar path in the `EPUBCHECK` environment
  variable), the tests also run it. If it is not, say that the file was not checked with
  epubcheck (on a Mac `brew install epubcheck` installs it with Java).
- **If you can open or render it**, look at the book in a reader (on macOS
  `open -a Books OUT.epub`; this also adds it to the user's Books library, so say so) or open
  a chapter XHTML with its CSS in a browser. Check the headings, a list, a long URL and a
  story in another language.
- **If you cannot render anything**, say so. The user opens the file in their reader.

## Language rules

The language files and the typography engine are the same as idml-publisher's
(`languages/languages.toml` for the common rules, `languages/<code>/rules.toml` for extras,
`references/language-packs.md` for the format, `references/typography.md` for what the rules do and what to check by eye). Add or change a rule the same way: write it
with the user's examples, run `epub_publisher.py test`, show the result. In the source
repository these files are copies of `shared/text-core/`; change them there and run
`tools/sync_shared.py`, so both skills get the change.

## Rules of thumb

- **The typography characters go into the XHTML as they are:** U+00A0 and U+202F, not
  entities. A forced break `<br>` becomes `<br/>`.
- **Balanced text, as on the web:** `text-wrap: balance` on headings, lead, quotes and
  captions; `text-wrap: pretty` with `hyphens: auto` on body text and lists; orphans and
  widows 2. Readers that do not know a property ignore it.
- **No-break spans** become `white-space: nowrap`; long URLs get no hyphenation and a break
  opportunity (`<wbr/>`) after each `/`.
- **Font sizes are relative** (em from the `_base` size), so the reader's font-size setting
  keeps working. Fonts are not embedded; name a fallback stack in `"epub": {"fonts": …}`.

More in `references/epub.md` (how each style property becomes CSS, package details) and
`references/lessons.md`. Read lessons.md, and add to it after each job.
