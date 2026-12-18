# idml-publisher

Turns source documents into **IDML** files that open in **Adobe InDesign** and **Affinity**.
The text comes in clean and styled, with the typography already done. The designer starts from
real paragraph styles and correct hidden characters, not from a pasted mess.

```
report.pdf / .docx / .md / .txt          previous edition, template or preset
            │                                          │
       extract.py                              you + the agent study it
            ▼                                          ▼
      draft.txt ── review ──▶ text.txt          styles.json
                                  └──────┬───────────┘
                                   build_idml.py  (+ language rules)
                                         ▼
                          report.idml + report_report.txt
```

## What you get

- **Clean paragraphs.** Lines broken by a PDF or by hard wraps are joined again. Words split
  by a hyphen at a line end are rejoined.
- **Structure by meaning.** Every paragraph gets a style key (`h1`, `text`, `perex`, `odr`,
  `pozn`, …) for what it *is*. Random bold or italic from Word is not kept.
- **Real styles.**
  - Paragraph styles: font, size, leading, spacing, alignment, keep options, bullets,
    numbering, tabs, spanning columns.
  - Character styles: bold, italic, colour, superscript, *No Break*, URL.
  - Colours as CMYK swatches.
  - No local formatting anywhere.
- **Layout skeleton.**
  - Page size, margins and columns.
  - A master page with folios (also vertical folios at the outer edge).
  - One story per chapter, in threaded text frames.
  - Smart Text Reflow on, so overset text adds pages.
- **Typography for the language**, done with hidden characters so it survives editing:
  - the language's own quotes,
  - dashes with a no-break space before them, so a line never starts with a dash,
  - one-letter words kept with the next word (`v~Praze`),
  - numbers kept with units and currency (`120~Kč`, `25~%`),
  - dates and ordinals,
  - digit groups (`1 250 000`),
  - French spacing,
  - phone numbers, accounts, e-mails and short URLs that never break,
  - long URLs that wrap only after `/`.
- **Balanced text, as on the web.**
  - Headings, lead paragraphs, quotes and captions get *Balance Ragged Lines*.
  - Body text and lists get a GREP style that stops a single word ending up alone on the last
    line.
  - Everything uses the *Adobe Paragraph Composer*.
- **A report.** It lists the page plan, the languages used, style warnings and places the
  typography rules probably missed.

## Languages

All of these get the common rules: quotes, dashes, one-letter words, number + unit,
abbreviations, ordinals, digit groups and French spacing. Each also gets the right InDesign
hyphenation language.

`cs` `sk` `pl` `de` `fr` `en` `en-gb` `es` `it` `pt` `nl` `hu` `ru` `uk` `sv` `fi` `da`

**Czech** also has detailed extras:
- academic titles and abbreviations (`Ing.~Jan`, `tzv.~fond`),
- legal forms (`s.~r.~o.`, `z.~s.`),
- initials, roman ordinals,
- `Praha~1`, postcodes, IČO, phone numbers,
- `89/2012~Sb.`,
- counted words (`598~projektů`).

The common rules are ported from the Station0 CMS, so a website and its printed report follow
the same rules.

A document can mix languages. Give a story its own language with `lang=de`, and it gets German
rules and German hyphenation.

Details and what to check by eye per language are in
[references/typography.md](skills/idml-publisher/references/typography.md).

## How to use it

Ask your agent in plain words (Claude Code, Codex, Copilot, Cursor…):

> Here is `VZ 2025.pdf`. Make an IDML in the same format as last year's report in
> `archive/2024.pdf`, with Czech typography.

> Turn `brochure.md` into an A4 IDML, German text, the colophon in English.

> Add a Slovak rule: the space after "č." before a number must not break. Examples: …

The agent follows the workflow in [SKILL.md](skills/idml-publisher/SKILL.md):

1. measures the reference layout, or picks a preset;
2. checks that the fonts are installed;
3. extracts the text and assigns the styles;
4. writes `styles.json`;
5. builds the IDML;
6. checks the result in Affinity, if it is installed;
7. reports every change it made to the text.

### Running it without an agent

The whole pipeline is a single command. It works on its own, or under any agent:

```bash
cd plugins/idml-publisher/skills/idml-publisher
python3 scripts/idml_publisher.py build source.docx --preset a4-report --lang cs -o out.idml   # quick draft
python3 scripts/idml_publisher.py extract source.pdf -o draft.txt      # .pdf needs: pip install pymupdf
python3 scripts/idml_publisher.py build draft.txt --styles my-styles.json -o out.idml          # after review
python3 scripts/idml_publisher.py typo cs 'Řekl "ahoj" a v Praze koupil 5 kg za 100 Kč.'
python3 scripts/idml_publisher.py presets        # also: languages, test
```

A raw source builds straight away, as a draft. For a real job, extract it, review the tags in
the draft, then build from the draft.

The last command prints the result with visible marks:

```
Řekl „ahoj“ a~v~Praze koupil 5~kg za 100~Kč.        (~ = no-break space)
```

### The tagged text

`text.txt` is plain text that you or the agent can edit and review in any editor:

```
=== 02 Projekty | cols=2
@h1 Projekty
@perex Oprava proběhla od 1. dubna do 30. září 2025.
@text Na střechu jsme použili 120 m2 šindele a {b:15 %} nákladů pokryla obec.
@odr první položka
@odrk poslední položka

=== 03 Zusammenfassung | lang=de
@h2 Kurz gesagt
@text Das Projekt kostete 1254300 Euro.
```

The full syntax is in [references/tagged-text.md](skills/idml-publisher/references/tagged-text.md).

### Presets

| Preset | Format |
|---|---|
| `a4-report` | A4, one column, Georgia + Helvetica Neue (on every Mac), English style names |
| `annual-report-215-square` | 215 × 215 mm, two columns, right-aligned headings, Czech style names. Uses commercial fonts (Lipa Agate, Urban Grotesk), so swap in your own. |

Copy a preset next to your job and change it there.

## Adding or fixing typography rules

The rules are TOML files, and every example in them is a test:

```toml
[[rule]]
id = "legal-sro"
description = "Legal form s. r. o."
pattern = '\bs\.( )r\.( )o\.'
group = 0
examples = [["Firma s. r. o.", "Firma s.~r.~o."]]
```

- The common table is `languages/languages.toml`; the language extras are
  `languages/<code>/rules.toml`.
- Give your agent the rule and a few examples in plain words. It writes the rule and runs the
  tests, so a new rule cannot break an old one.
- Format guide: [references/language-packs.md](skills/idml-publisher/references/language-packs.md).

```bash
python3 -m unittest discover -s tests        # all tests
python3 scripts/test_languages.py cs         # Czech examples, readable output
```

## What is checked, and what is not

- **Every build:** the IDML package structure and every XML part are checked automatically.
- **Affinity:** if it is installed and the agent can see it (in Claude Code through the
  Affinity connector), the agent opens the file and looks at the pages.
  Affinity ignores *span columns*, and may ignore *Balance Ragged Lines* and GREP styles.
  That is Affinity, not the file.
- **InDesign is the real target.** A 27-page annual report built this way opened and worked in
  InDesign. The newer settings (balance, the no-runt GREP style) still need a first check in
  InDesign; please report what you find.

## Requirements

- Python 3.9+ (standard library only; on 3.9–3.10 a built-in TOML reader replaces `tomllib`).
- For PDF sources: `pymupdf`.
- Optional: Affinity with MCP enabled, for visual checks.

## Version history

- **0.3** – agent-neutral: single command (`idml_publisher.py`), instructions without tool names,
  install steps for other agents.
- **0.2** – multilingual typography (17 languages), per-story language, balanced text, unit
  tests.
- **0.1** – first version: Czech typography, PDF/DOCX/Markdown input, two presets.
- **0.3.1** – the language-rule guide (`typography.md`) and the text format (`tagged-text.md`) are shared by all three publisher skills; the IDML-only notes moved to `idml-notes.md`.
