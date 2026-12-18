# Lessons from real jobs

Add an entry after each job: what worked, what the designer had to fix, and what InDesign or
Affinity did differently. When a lesson repeats, turn it into a rule in SKILL.md or the scripts.

## 2026-10 – Annual report of a Czech foundation, 215 × 215 mm (first job)

- **Source:** Word → PDF, 39 pages: 28 text, 11 scanned audit/financial pages. Reference: the
  2018 edition as PDF. That design became `presets/annual-report-215-square`.
- **PDF line rejoining** works well with these break rules:
  - an empty line,
  - a short line ending with `.:!?“`,
  - a change of font size,
  - a list marker.

  About 10 % of paragraphs still needed manual review: bold labels glued to the next
  paragraph, a name merged with its bio.
- **Word formatting was unreliable:** whole answers in italics, bold split mid-word ("B" +
  "ývalá"). Styles were assigned by meaning instead.
- **A forced break before a long URL** in a justified paragraph looked terrible. Fix: the URL
  goes in its own paragraph.
- **The TOC with tab stops** wrapped in a 2-column frame in Affinity. Fix: TOC story `cols=1`.
- **InDesign:** the user opened the IDML and said it "seems to be working" (2026-11-04).
  Not yet confirmed one by one:
  - span columns,
  - bullets (×) and the numbered list,
  - OpenType superscript,
  - folio rotation,
  - Smart Text Reflow.

  Record anything the designer has to fix.

## 2026-12 – generalised into idml-publisher

- The Czech rules moved to `languages/cs/rules.toml` with examples as tests. Converting them
  turned up two bugs that the old code had:
  - "vložka 70": only single-digit numbers were kept together;
  - "m2 šindele": the digit in "m2" was treated as a short number.
- Affinity reuses an already-open document with the same path, so a rebuilt file looked
  unchanged. Use a new filename for each check.
- **Multilingual typography** (from Station0) is now the common layer. Porting it turned up
  three things:
  - Station0's unit list contains `s`, which glued the Czech preposition to a preceding year
    ("2021~s~nesmírnou"). Units that are also one-letter words are now excluded.
  - Bank accounts would have been digit-grouped. Numbers glued to `/` or `-` are now skipped.
  - A regex mistake: `»` inside a negated character class excluded it instead of allowing it,
    which broke the French `»~:` spacing. The unit tests caught it.
- **InDesign names, checked against real exports on disk** (NOF 2022, Forestris, Eyedea):
  - `Composer="HL Composer"`, without `$ID/`;
  - `BalanceRaggedLines` is an enumeration inside `<Properties>`, not an attribute.
- **Language names** match Affinity's IDML importer table.

## 2026-12 – agent-neutral (0.3)

- The skill runs in any agent that reads SKILL.md folders. Everything goes through one
  command, `scripts/idml_publisher.py`.
- **Python version.** A bare environment (as another agent might start it) runs macOS's
  `/usr/bin/python3`, which is 3.9 and has no `tomllib`. `scripts/mini_toml.py` is the fallback;
  a test checks it reads every language file exactly like `tomllib`. CI runs Python 3.12 and 3.9 in Docker containers (`python:3.x-slim`): GitHub's Ubuntu runner no longer offers 3.9, and the macOS runner sat in the queue until it was cancelled.
- **Portability check.** Copy the skill folder somewhere else, then run
  `env -i PATH=/usr/bin:/bin /usr/bin/python3 -I scripts/idml_publisher.py test`.

## 2026-12 – shared text core (with epub-publisher)

- The tagged-text reader, the inline-tag parser and the balance / no-runts decision moved
  from `build_idml.py` into a shared `scripts/tagged.py`. The typography engine, language
  files, extractor, presets and examples are now copies of `shared/text-core/` in the
  repository (kept in sync by `tools/sync_shared.py`, checked in CI). The IDML output of all
  examples stayed byte-identical.

## 2026-12 – a missing italic in the square preset (found by pdf-publisher)

- `annual-report-215-square` sets the character style `i` ("Kurzíva") to `Italic` of the body
  face, Lipa Agate Low Nar. The cuts activated on the test machine (Adobe Fonts: 300, 400,
  500, 700, all upright) have no italic, so InDesign or Affinity marks "Lipa Agate Low Nar
  Italic" as a missing font wherever `{i:}` is used. The IDML is still correct: install an
  italic, or give `i` another font in the job's styles.json. pdf-publisher stops on the same
  case and names the style (`character style {i:} in @text`).
