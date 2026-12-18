# pdf-publisher

Turns source documents, or the tagged text of an
[idml-publisher](../idml-publisher/README.md) job, into a **finished, typeset PDF**, without a
layout program. One reviewed text and one styles file give two PDFs:

- **print**: for the printer, with bleed, crop marks, CMYK and the right page boxes;
- **screen**: for reading and the web, with RGB, links, bookmarks and accessibility tags.

```
report.pdf / .docx / .md / .txt         styles.json of the job, or a preset
            │                                          │
       extract.py                                      │
            ▼                                          │
      draft.txt ── review ──▶ text.txt ────────────────┤
                                               build_typ.py  (+ language rules)
                                                       ▼
                                   report.typ ── Typst ──▶ report.pdf + report_report.txt
```

The typesetting is done by [Typst](https://typst.app), a free, single-program typesetting
engine with the line breaking of TeX. Why Typst, and how every style setting maps to it, is in
[references/design.md](skills/pdf-publisher/references/design.md).

## What you get

- **The design of the styles file**, not a generic look: page size, margins (inside/outside),
  columns, every paragraph and character style, CMYK colours, the folio (also vertical at the
  outer edge). The same `styles.json` that builds the IDML.
- **Typography a designer can sign off:**
  - justified text with whole-paragraph line breaking (Knuth–Plass) and small letter-spacing
    limits, hyphenation per language;
  - exact leading (baseline to baseline, as in InDesign);
  - no widows and orphans, no single short word on the last line of body text;
  - balanced headings, lead paragraphs, quotes and captions;
  - headings kept with the next paragraph, keep-together blocks;
  - the language's quotes, dashes, no-break spaces, numbers with units (the same rules as the
    IDML and the EPUB, 17 languages, detailed Czech rules);
  - long URLs that wrap only after `/`.
- **Layout:** each story on new pages, columns balanced around spanning headings and at the end
  of a story, lists, numbered lists, tab stops, covers without folio, text set at the top,
  bottom or centre of the page, background colours and pictures to the bleed edge, a table of
  contents from the headings.
- **Print PDF:** trim size + bleed (3 mm by default), optional crop marks, **TrimBox and
  BleedBox**, all colours CMYK (black text 0/0/0/100), fonts embedded and subset, a check that
  every picture has 300 ppi at its placed size.
- **Screen PDF:** RGB, clickable URLs, e-mails and table of contents, bookmarks, title and
  languages in the metadata, **tagged PDF/UA-1 + PDF/A-2a** when the content allows it, pictures
  downsampled to 150 ppi (macOS).
- **A report:** page plan per story, page boxes, the PDF standard reached, embedded fonts,
  colour spaces used, picture resolution, left-out paragraphs, places the typography rules
  probably missed, and what the tool does not check.

## Install

In Claude Code:

```
/plugin marketplace add lexislav/skills
/plugin install pdf-publisher@lexislav
```

Other agents: see the [root README](../../README.md#other-agents). Typst is needed as well (below).

## How to use it

Ask your agent in plain words:

> Make a print PDF with crop marks from `text.txt` and `styles.json`, and a screen version for
> the website.

> Here is `report.docx`. Make an A4 PDF for reading on screen, Czech typography.

The agent follows [SKILL.md](skills/pdf-publisher/SKILL.md): it checks Typst and the fonts,
prepares the text, builds both targets, looks at the pages if it can, and reports what was and
was not verified.

### Running it without an agent

```bash
brew install typst                      # macOS; other systems: see the message the build prints
cd plugins/pdf-publisher/skills/pdf-publisher
python3 scripts/pdf_publisher.py build examples/sample-report/text.txt --preset a4-report --lang cs --target print --marks -o print.pdf
python3 scripts/pdf_publisher.py build examples/sample-report/text.txt --preset a4-report --lang cs --target screen -o screen.pdf
python3 scripts/pdf_publisher.py typ text.txt --styles styles.json -o out.typ      # Typst source only
python3 scripts/pdf_publisher.py test
```

The build stops when a font or one of its weights is missing, and names the styles that ask
for it; it never swaps a font silently. Fonts from a font manager (RightFont, Adobe Fonts) may
need `--font-path`: when the script finds the missing family in a font manager's folder, it
prints the exact path. To avoid repeating it, put your own folders in
`~/.config/pdf-publisher/config.toml`:

```toml
font_paths = ["~/Fonts/Foundries.rightfontlibrary/fonts"]
```

or in the environment variable `PDF_PUBLISHER_FONT_PATHS`. Keep machine paths out of presets.

### Presets

The same presets as idml-publisher:

| Preset | Format |
|---|---|
| `a4-report` | A4, one column, Georgia + Helvetica Neue (on every Mac) |
| `annual-report-215-square` | 215 × 215 mm, two columns, right-aligned headings, vertical folio. Commercial fonts (Lipa Agate, Urban Grotesk); swap in your own. Its italic character style (`{i:}`) needs an italic of the body face, Lipa Agate Low Nar; without one installed the build stops until you map it (`--font-map`) or accept upright text (`--allow-font-fallback`). |

## What is checked, and what is not

- **Every build:** fonts before compiling; page boxes, fonts, colours, links and bookmarks
  read back from the finished PDF; the tests build both targets and check the boxes.
- **Not guaranteed for commercial print:** a certified **PDF/X** file with the printer's
  **ICC output intent**, and **preflight**. Typst has no PDF/X mode. The print PDF has what
  printers check first (boxes, CMYK, embedded fonts, resolution), but ask the printer to
  preflight it, or run Acrobat's *Preflight → Convert to PDF/X-4*. With `--icc PROFILE.icc
  --output-condition FOGRA39` the profile is embedded as output intent, without a PDF/X claim.
- **RGB pictures** in a print PDF are reported, not converted.
- **Hyphenation minimums** per language (e.g. 3 letters in Czech) cannot be set in Typst.

## Requirements

- Python 3.9+ (standard library only).
- [Typst](https://github.com/typst/typst) 0.15 or newer (`brew install typst`,
  `winget install --id Typst.Typst`, or `cargo install --locked typst-cli`).
- For PDF sources: `pymupdf`. For downsampling screen pictures: macOS `sips` (built in).

## Version history

- **0.1** – first version: print and screen targets, TrimBox/BleedBox, crop marks, balanced
  columns, TOC from headings, PDF/UA + PDF/A for screen, reports, tests.
- **0.1.1** – the language-rule guide (`typography.md`) and the text format (`tagged-text.md`) are shared by all three publisher skills; PDF-only options moved to `pdf-options.md`.
