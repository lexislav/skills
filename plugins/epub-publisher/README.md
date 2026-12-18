# epub-publisher

Turns source documents, or the tagged text of an
[idml-publisher](../idml-publisher/README.md) job, into a valid **EPUB 3** e-book. A printed
report and its e-book can come from one reviewed text, with the same typography.

```
report.pdf / .docx / .md / .txt         styles.json of the print job, or a preset
            │                                          │
       extract.py                                      │
            ▼                                          │
      draft.txt ── review ──▶ text.txt ────────────────┤
                                                build_epub.py  (+ language rules)
                                                       ▼
                                      report.epub + report_report.txt
```

## What you get

- **A valid EPUB 3 package:** `mimetype` first and uncompressed, `container.xml`, an OPF with
  title, languages, identifier and modification date, a `nav.xhtml` table of contents and a
  `toc.ncx` for older readers, an optional cover.
- **One chapter per story.** Every `=== story` of the tagged text is its own XHTML file and
  starts on a new page in the reader.
- **A table of contents from the headings:** `h1` entries with their `h2` underneath.
- **CSS from the same styles file.** Each paragraph style becomes a class (`p.text`,
  `h1.h1`, `li.odr`), each character style a span (`span.b`). Sizes are relative, so the
  reader's font-size setting keeps working. Lists become real `<ul>`/`<ol>` lists.
- **Languages:** `lang` on every chapter from the document language and the story's
  `lang=`, so readers hyphenate each language correctly.
- **Typography for the language**, the same as in print (17 languages, detailed Czech rules):
  quotes, dashes, one-letter words, numbers with units, dates, digit groups, French spacing.
  The no-break characters (U+00A0, U+202F) go into the text as they are.
- **Balanced text, as on the web:** `text-wrap: balance` on headings, lead, quotes and
  captions; `text-wrap: pretty` and hyphenation on body text; orphans and widows.
  No-break spans become `white-space: nowrap`; long URLs are not hyphenated and may break
  after `/`.
- **Images:** `@img path | alt text` places an image, with the following `@foto` paragraph
  as its caption. The build warns when the alt text is missing.
- **Accessibility metadata** (schema.org) computed from the content: access modes, features
  (structural navigation, table of contents, reading order, alternative text), no hazards,
  and a summary. Override it in `styles.json`.
- **Print presets read well as e-books:** the `"epub"` section of a styles file maps print
  fonts to screen font stacks and can turn right-aligned print headings left
  (`"align"`), or change single styles (`"styles"`).
- **Left out by default:** designer notes (`pokyn`), a printed table of contents and folios.
- **A report:** chapters with their language, the table of contents, what was left out, and
  places the typography rules probably missed.

## How to use it

Ask your agent in plain words:

> Make an EPUB from `report.docx`, Czech typography, title "Annual report 2025", cover
> `cover.jpg`.

> We have the IDML job for the annual report. Make the e-book from the same text and styles.

### Running it without an agent

```bash
cd plugins/epub-publisher/skills/epub-publisher
python3 scripts/epub_publisher.py build source.docx --preset a4-report --lang cs -o out.epub     # quick draft
python3 scripts/epub_publisher.py extract source.pdf -o draft.txt      # .pdf needs: pip install pymupdf
python3 scripts/epub_publisher.py build draft.txt --styles my-styles.json \
        --title "Annual report 2025" --author "Example society" --cover cover.jpg -o out.epub
python3 scripts/epub_publisher.py typo cs 'Řekl "ahoj" a v Praze koupil 5 kg za 100 Kč.'
python3 scripts/epub_publisher.py test           # also: presets, languages
```

The tagged text and the styles are described in
[references/tagged-text.md](skills/epub-publisher/references/tagged-text.md); how each style
property becomes CSS, and the EPUB-only `"epub"` section of styles.json, in
[references/epub.md](skills/epub-publisher/references/epub.md).

## Shared with idml-publisher

The typography engine, the language rules, the tagged-text reader, the extractor, the presets
and the examples are the same files in both skills. In this repository they live once, in
[`shared/text-core/`](../../shared/README.md), and `tools/sync_shared.py` copies them into each
skill; CI fails when a copy differs. Each skill folder therefore still works on its own when
it is copied into an agent's skills folder.

## What is checked, and what is not

- **Every test run:** the examples build with both presets; the zip structure, well-formed
  XML of every XHTML/OPF/NCX part, the manifest, the navigation links, the `lang`
  attributes, the CSS classes and the typography characters are checked. The same input
  builds to the same bytes when `SOURCE_DATE_EPOCH` is set.
- **epubcheck**, the reference validator, runs in the tests when it is installed; otherwise
  that one test is skipped. To enable it on a Mac: `brew install epubcheck` (Homebrew brings
  Java with it), or point `EPUBCHECK` at the jar. **0.1 has not been through epubcheck yet**
  (no Java on the development Mac).
- **Readers:** 0.1 has not yet been checked visually in a reader. Please open the bilingual
  example in Apple Books, Thorium or Kobo and report what you see.

## Not supported (yet)

Tables, footnotes, in-text links other than plain URLs, embedded fonts, and images other
than `@img` lines and the cover.

## Requirements

- Python 3.9+ (standard library only).
- For PDF sources: `pymupdf`.
- Optional: `epubcheck` (Java) for validation.

## Version history

- **0.1** – first version: EPUB 3 from tagged text or a raw source, CSS from styles.json,
  nav + NCX, cover, `@img` images, accessibility metadata, e-book overrides for print styles,
  per-story language, balanced text, shared text core with idml-publisher.
- **0.1.1** – the language-rule guide (`typography.md`) and the text format (`tagged-text.md`) are shared by all three publisher skills; the EPUB-only notes moved to `epub.md`.
