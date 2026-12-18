---
name: idml-publisher
description: Turn PDF, DOCX, Markdown or plain text into an IDML file for InDesign or Affinity – clean paragraphs, real paragraph and character styles, page layout with master page and threaded frames, and typography for the language done with hidden characters (quotes, dashes, no-break spaces, numbers with units, dates; 17 languages, detailed Czech rules; bilingual documents). Use when a document must be prepared for typesetting or layout ("pro sazbu", "for the designer"), an IDML/InDesign/Affinity file is wanted from source text, styles should be applied to text, or typography rules for a language are added or changed.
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

`SKILL_DIR` below = the folder that contains this file. Everything runs through one command
(Python 3.9+, standard library only; PDF sources also need `pymupdf`):

```
python3 "$SKILL_DIR/scripts/idml_publisher.py" build SOURCE --preset a4-report --lang cs -o OUT.idml
python3 "$SKILL_DIR/scripts/idml_publisher.py" extract SOURCE -o draft.txt
python3 "$SKILL_DIR/scripts/idml_publisher.py" typo cs "text to try"
python3 "$SKILL_DIR/scripts/idml_publisher.py" test
python3 "$SKILL_DIR/scripts/idml_publisher.py" presets | languages
```

`build` accepts reviewed tagged text, or a raw source for a quick draft. For a real job,
extract first, review the draft (steps 3–4), then build from it. The scripts do the
typography and the IDML; your part is the judgment: structure, style choices, design,
and reporting changes.

## Workflow

1. **Target format.** Look for a reference (previous edition PDF, template, brand manual).
   - With a reference PDF, measure it: page size, margins, columns, body size/leading,
     heading fonts, alignment, accent colours, folio. Snippets are in
     `references/analyse-reference.md`.
   - Without one, start from the closest preset in `presets/` and ask for the fonts and format.
     Don't invent a design the user didn't ask for.
2. **Fonts.** Check the fonts are installed (macOS `system_profiler SPFontsDataType`, Linux
   `fc-list`). If you can't check, ask the user.
   Write family and style names exactly as the OS reports them; InDesign matches on those.
3. **Extract**: `idml_publisher.py extract SOURCE -o draft.txt` (`--pages 1-28` for PDF; `--map perex=quote`
   to rename style keys).
   - PDF: lines broken by the PDF are rejoined.
   - DOCX: Word heading styles become h1–h3.
   - Markdown: headings, lists, quotes and emphasis are mapped, and every `# ` starts a story.
   - Plain text: blank lines separate paragraphs.
   - PDF needs PyMuPDF. If it is missing, make a virtual environment in a temporary folder:
     `python3 -m venv venv && venv/bin/pip install pymupdf`, and run the command with `venv/bin/python3`.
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
6. **Language.**
   - Set `document.language`, or pass `--lang`. The 17 languages in
     `languages/languages.toml` get the common rules; `languages/<code>/rules.toml` adds extras
     (Czech).
   - For a story in another language, write `=== Name | lang=de`.
   - Tune the rules with `"typography": {…}` in styles.json (`references/typography.md`).
   - A language outside the table gets only the hyphenation language. Say so, and offer to
     add it.
7. **Build**: `idml_publisher.py build text.txt --styles styles.json -o OUT.idml [--lang cs]`.
   Read the report (page plan, languages, style warnings, typography leftovers). To see where
   no-break spaces land: `idml_publisher.py typo cs "some text"` (`~` = no-break space,
   `^` = fixed no-break space).
8. **Verify** (next section). Fix, rebuild, re-check.
9. **Report** to the user:
   - where the files are,
   - which styles were created,
   - which typography rules were handled,
   - the full list of text changes,
   - open questions in the source,
   - what was *not* verified.

## Verification

Use whatever your environment offers, and tell the user what was checked and what was not.

- **Always:** `idml_publisher.py test` passes, and the build report has no unexpected leftovers.
  The tests also check that every XML part of a built IDML parses.
- **If you can render the layout** (an Affinity or InDesign connection, or a screenshot tool),
  look at the cover, a dense text spread, lists, tables of contents and the imprint.
  - Affinity: open the file in the app (on macOS `open -a Affinity OUT.idml`). If you have its
    scripting tools, get the current document and render its spreads; loading a document from
    a script is not permitted.
  - **Give every rebuild a new filename.** Affinity reuses an already-open document with the
    same path, so you would look at a stale render.
  - Affinity ignores *span columns*, and may ignore Balance Ragged Lines and GREP styles. The
    file is not wrong.
- **If you cannot render anything**, say so. The user checks the file in InDesign.
- **InDesign is the real target.** Say what was checked only in Affinity, or not visually at all.

## Language rules

- **Common rules:** a row per language in `languages/languages.toml` (quotes, one-letter words,
  dash, digit groups, number abbreviations, InDesign language).
- **Extras:** `languages/<code>/rules.toml`. Each rule has a description, a regex, and
  examples (input → expected output); the examples are the tests.

All tests:

```
python3 "$SKILL_DIR/scripts/idml_publisher.py" test       # common layer, Station0 cases, all packs, builds
python3 "$SKILL_DIR/scripts/idml_publisher.py" test cs    # one pack's examples, readable output
```

When the user gives you typesetting rules for a language, whether new or a correction:

1. Write each rule as a `[[rule]]` (or `[[normalize]]`, `[[nobreak]]`, `[[check]]`) with the
   user's own examples. Add `counter` examples for text the rule must not touch.
2. Run the tests. Every old example must still pass. If one breaks, fix the new rule; don't
   edit the old example unless the user says the old behaviour was wrong.
3. Show the user the rule, its examples and the test result.

In the source repository the language files and the shared scripts are copies of
`shared/text-core/`; change them there and run `tools/sync_shared.py`, so every skill that
shares them (also epub-publisher) gets the change.

What the rules do and what to check by eye per language: `references/typography.md`. The rule
file format and how to start a new language: `references/language-packs.md`. A blank pack to
copy is in `languages/_template/`.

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
- **Balanced text is written into the styles.** Headings, lead, quotes and captions get
  Balance Ragged Lines; justified text and lists get a no-runt GREP style; everything uses
  the Paragraph Composer. Override per style with `balance` / `no_runts`. Affinity may ignore
  balance and GREP styles, so check them in InDesign.

More in `references/idml-notes.md` (IDML format details) and `references/lessons.md`
(experience from real jobs). Read lessons.md, and add to it after each job.
