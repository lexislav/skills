---
name: pdf-publisher
description: Turn PDF, DOCX, Markdown, plain text or the tagged text of idml-publisher into a finished, typeset PDF in two flavours from one source – print (trim + bleed, crop marks, TrimBox/BleedBox, CMYK, 300 ppi check, embedded fonts) and screen (RGB, links, bookmarks, tagged PDF/UA + PDF/A, small images). Real paragraph styles from styles.json, Knuth–Plass justification, hyphenation and typography for the language (17 languages, detailed Czech rules). Use when a print-ready or screen PDF is wanted from source text or from a layout job, without InDesign.
---

# PDF publisher

Tagged text + styles in, a finished PDF out. The text and `styles.json` are the same files that
idml-publisher turns into an InDesign document, so the PDF is that design, typeset without a
layout program. Typst (an external program) does the typesetting.

```
SOURCE (pdf/docx/md/txt) ─extract.py─▶ draft.txt ─(you edit)─▶ text.txt ─┐
preset / styles.json of the job ─────────────────────────────────────────┼─build_typ.py─▶ OUT.typ ─typst─▶ OUT.pdf
languages/<code>/rules.toml ─────────────────────────────────────────────┘      + OUT_report.txt
```

`SKILL_DIR` below = the folder that contains this file. Everything runs through one command
(Python 3.9+, standard library only; Typst ≥ 0.15 makes the PDF):

```
python3 "$SKILL_DIR/scripts/pdf_publisher.py" build text.txt --styles styles.json --target print --marks -o OUT-print.pdf
python3 "$SKILL_DIR/scripts/pdf_publisher.py" build text.txt --styles styles.json --target screen -o OUT-screen.pdf
python3 "$SKILL_DIR/scripts/pdf_publisher.py" build SOURCE --preset a4-report --lang cs -o OUT.pdf   # quick draft
python3 "$SKILL_DIR/scripts/pdf_publisher.py" typ text.txt --styles styles.json -o OUT.typ           # source only
python3 "$SKILL_DIR/scripts/pdf_publisher.py" extract SOURCE -o draft.txt
python3 "$SKILL_DIR/scripts/pdf_publisher.py" typo cs "text to try"
python3 "$SKILL_DIR/scripts/pdf_publisher.py" test
python3 "$SKILL_DIR/scripts/pdf_publisher.py" presets | languages
```

Useful `build` options: `--bleed MM`, `--marks`, `--font-path DIR`, `--font-map "A=B"`,
`--allow-font-fallback`, `--title`, `--author`, `--png` (page previews),
`--icc PROFILE.icc --output-condition FOGRA39`.

The scripts do the typography, layout and checks; your part is the judgment: structure, style
choices, the target, and reporting honestly what was and was not verified.

## Workflow

1. **Engine.** If `build` exits with code 3, Typst is missing: the `.typ` was written, and the
   message gives the exact install command. Ask the user before installing anything.
2. **Text.** If the job already has a reviewed `text.txt` (from idml-publisher or
   epub-publisher), use it as it is. Otherwise extract (`extract SOURCE -o draft.txt`; PDF
   sources need PyMuPDF – if it is missing, make a virtual environment in a temporary folder
   and install it there), review the tags (`references/tagged-text.md`), and **list every
   editorial change** for the user.
3. **Styles.** Use the job's `styles.json` if there is one, else copy the closest preset and
   ask for fonts and format. PDF-only settings go in a `"pdf"` section (`references/pdf-options.md`).
4. **Target.** Ask which PDF is wanted if the user did not say:
   - `print` – for a printer: bleed (default `document.bleed_mm`, 3 mm), `--marks` if the
     printer wants crop marks, CMYK, TrimBox + BleedBox;
   - `screen` – for reading and the web: RGB, links, bookmarks, PDF/UA + PDF/A.
   Both can be built from the same files.
5. **Fonts.** The build stops when a font family or a weight/style is missing, naming it and the
   styles that ask for it. Fonts from a font manager often need `--font-path`; when the script
   finds the family in a font manager's folder it prints the exact `--font-path`. If the user
   wants it every time, it goes in `~/.config/pdf-publisher/config.toml` (`font_paths = [...]`)
   or `PDF_PUBLISHER_FONT_PATHS`, not in the preset. Never substitute silently: `--font-map` or
   `--allow-font-fallback` only with the user's agreement, and say so in the report.
6. **Build** and read the report: page plan per story (stories that grew), page boxes,
   standard reached (and why not a stricter one), embedded fonts (a font not asked for = a
   glyph fell back), colour spaces used, image resolution, left-out paragraphs, typography
   leftovers, Typst warnings.
7. **Verify** (next section). Fix, rebuild, re-check.
8. **Report** to the user: where the files are, the target and what it guarantees, the report's
   warnings, the full list of text changes, and what was *not* verified.

## Verification

- **Always:** `pdf_publisher.py test` passes (it also checks the boxes of real builds when Typst
  is installed), and the build report has no unexpected warnings.
- **If you can look at images:** build with `--png` (or run `typst compile --format png
  --ppi 60 OUT.typ "p{0p}.png"`) and look at the cover, a dense text spread, lists, the table of
  contents and the folios. These previews show the trim size only.
  - To see the bleed and crop marks, render the PDF itself, if a renderer is available (on
    macOS `sips -s format png OUT.pdf --out page1.png` renders page 1 with the full page).
  - If a reference exists (the IDML of the same job in InDesign or Affinity, a previous
    edition), compare page plan, column breaks and headings with it.
- **If you cannot look at images,** say so; the report and tests are then all that was checked.
- **Never claim PDF/X or printer-ready colour.** The print PDF is CMYK with correct boxes and
  embedded fonts, but a real PDF/X output intent and preflight are not guaranteed: tell the
  user to preflight it in Acrobat or ask the printer (`references/design.md` §4).

## Rules of thumb

- **Each story starts on a new page** (as in the IDML); `pages=N` is a minimum.
- **Spanning paragraphs** (`"span": true`) balance the columns before them; the end of a
  story is balanced too.
- **Headings** must be `h1`…`h6` to become bookmarks and TOC entries. A TOC comes from
  `=== Contents | toc=2`; the old tab-based `toc1`/`toc2` paragraphs still work.
- **Designer notes** (`@pokyn`) are left out of the PDF and listed in the report.
- **Long URLs** wrap only after `/`; short URLs, e-mails, phone numbers stay unbroken.
- **Images:** `@img FILE | alt text`. Print wants 300 ppi at placed size and CMYK; RGB images
  are reported, not converted.

How it is built and why (engine choice, every style mapping, limits): `references/design.md`.
What the language rules do and what to check by eye: `references/typography.md`; the rule file format: `references/language-packs.md`. Experience from jobs: `references/lessons.md` –
read it, and add to it after each job.
