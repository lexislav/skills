---
name: idml-publisher
description: Turn source documents (PDF, DOCX, Markdown, plain text) into an InDesign/Affinity IDML file – rejoin broken paragraphs, give the text a clean structure, apply paragraph and character styles, apply the language's typesetting rules with hidden characters (no-break spaces after one-letter prepositions, numbers with units and currency, dates, titles, legal forms, URLs…) and generate the IDML with page format, master page and threaded text frames. Language rules live in editable rule packs (Czech included) with examples that run as tests. Use when the user wants a document prepared for typesetting, an IDML/InDesign/Affinity file built from source text, styles applied to text, typography rules for a language added or changed, or text cleaned up "for the designer / for layout / pro sazbu".
---

# IDML publisher

Source text in, IDML out: real paragraph/character styles, paragraphs rejoined, and the
language's typesetting rules applied with hidden characters. The IDML opens in InDesign
(the real target) and in Affinity.

```
SOURCE (pdf/docx/md/txt) ─extract.py─▶ draft.txt ─(you edit)─▶ text.txt ─┐
reference layout / preset ─(you study)─▶ styles.json ────────────────────────┼─build_idml.py─▶ OUT.idml + OUT_report.txt
languages/<code>/rules.toml ────────────────────────────────────────────────┘
```

`SKILL_DIR` below = the folder of this file. Run scripts by full path, e.g.
`python3 "$SKILL_DIR/scripts/build_idml.py" …`. Python 3.11+ (uses `tomllib`); PDF
extraction also needs PyMuPDF.

## Workflow

1. **Target format.** Look for a reference (previous edition PDF, template, brand manual).
   - With a reference PDF, measure it: page size, margins, columns, body size/leading,
     heading fonts, alignment, accent colours, folio. Snippets are in
     `references/analyse-reference.md`.
   - Without one, start from the closest preset in `presets/` and ask for the fonts and format.
     Don't invent a design the user didn't ask for.
2. **Fonts.** Check the fonts are installed (`system_profiler SPFontsDataType`, or `fc-list`).
   Write family and style names exactly as the OS reports them; InDesign matches on those.
3. **Extract**: `extract.py SOURCE -o draft.txt` (`--pages 1-28` for PDF; `--map perex=quote`
   to rename style keys).
   - PDF: lines broken by the PDF are rejoined.
   - DOCX: Word heading styles become h1–h3.
   - Markdown: headings, lists, quotes and emphasis are mapped, and every `# ` starts a story.
   - Plain text: blank lines separate paragraphs.
   - PDF needs PyMuPDF. Make a venv in the scratchpad: `python3 -m venv venv && venv/bin/pip install pymupdf`.
   - Scanned pages have no text. Mark them as placeholders for the designer.
4. **Write `text.txt`** from the draft (syntax: `references/tagged-text.md`).
   - Make one `=== Story` per chapter.
   - Give every paragraph a style key by its meaning, not by the source's formatting. Word
     bold and italic are often random; keep only emphasis that means something.
   - Fix wrong paragraph breaks, merge split lines, and split run-on lists.
   - Put instructions for the designer in a `@pokyn` style with a loud non-print colour.
   - Fix only obvious typos. **List every editorial change** for the user.
5. **Write `styles.json`.** Copy the closest preset and adapt it (schema in
   `references/tagged-text.md`).
   - Use style names in the user's language.
   - Every visual property belongs in a style; no local overrides.
6. **Language.** Set `document.language`, or pass `--lang`. If `languages/<code>/rules.toml`
   exists, its rules are applied. If not, only the InDesign hyphenation language is set; say
   so to the user and offer to start a pack (see "Language packs" below).
7. **Build**: `build_idml.py text.txt styles.json -o OUT.idml [--lang cs]`. Read the report
   (page plan and typography leftovers). To see where no-break spaces landed:
   `python3 scripts/typography.py cs "some text"` (`~` = no-break space, `^` = fixed no-break space).
8. **Verify** (next section). Fix, rebuild, re-check.
9. **Report** to the user:
   - where the files are,
   - which styles were created,
   - which typography rules were handled,
   - the full list of text changes,
   - open questions in the source,
   - what was *not* verified.

## Verification

- **XML:** check every part of the zip parses (`xml.dom.minidom`).
- **Affinity** (if installed):
  - Open the file with `open -a Affinity OUT.idml`. `Document.load` from a script is not permitted.
  - Then use the Affinity MCP tools: `execute_script` for `Document.current.sessionUuid`, then `render_spread`.
  - **Give every rebuild a new filename.** Affinity reuses an already-open document with the same path, so you would look at a stale render.
  - Affinity ignores *span columns*. A heading that spans columns in InDesign sits in one column there; the file is not wrong.
- **InDesign** is the real target. It is usually not installed where the skill runs, so tell the
  user what was checked only in Affinity.

## Language packs

The rules for each language are in `languages/<code>/rules.toml`. Each rule has a description,
a regex, and examples (input → expected output). The examples are the tests:

```
python3 "$SKILL_DIR/scripts/test_languages.py"        # all packs
python3 "$SKILL_DIR/scripts/test_languages.py" cs     # one pack
```

When the user gives you typesetting rules for a language, whether new or a correction:

1. Write each rule as a `[[rule]]` (or `[[normalize]]`, `[[nobreak]]`, `[[check]]`) with the
   user's own examples. Add `counter` examples for text the rule must not touch.
2. Run the tests. Every old example must still pass. If one breaks, fix the new rule; don't
   edit the old example unless the user says the old behaviour was wrong.
3. Show the user the rule, its examples and the test result.

Format, notation and how to start a new language: `references/language-packs.md`. A blank pack
to copy is in `languages/_template/`.

## Rules of thumb (learned on real jobs)

- **No forced break (`<br>`) inside a justified paragraph.** InDesign stretches the line before
  it. Split it into separate paragraphs (`textr` + `text`); the Markdown extractor already does
  this. `<br>` is fine in left- or right-aligned styles.
- **Long URLs** go in their own paragraph. The builder gives them a *No Language* style with
  discretionary breaks after `/`. Short URLs, e-mails, phone and account numbers get *No Break*.
- **A tab-based TOC** needs a frame wide enough for its tab stops. Use `cols=1` for that story.
- **Overset is expected.** Pages per story are estimated, and Smart Text Reflow is on.
- **Keep options belong in styles.** Headings keep with next; a project's name and details stay
  together; widows and orphans are 2/2.

More in `references/idml-notes.md` (IDML format details) and `references/lessons.md`
(experience from real jobs). Read lessons.md, and add to it after each job.
