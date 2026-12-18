# pdf-publisher – design

How tagged text becomes a finished PDF, and why it is built this way. Read this before changing
`scripts/build_typ.py` or `scripts/pdfbox.py`.

```
text.txt ──tagged.py + typography.py──▶ stories, runs (same characters as the IDML)
styles.json ──────────────────────────▶ page geometry, paragraph/character styles, colours
            build_typ.py ─▶ OUT.typ ─typst compile─▶ raw PDF ─pdfbox.py─▶ OUT.pdf + OUT_report.txt
```

The tagged text and `styles.json` are the same files `idml-publisher` uses. The PDF is a
second rendering of the same job, not a different design.

## 1. Engine: Typst

Checked against Typst **0.15.1** (Homebrew, December 2026).

| Need | Typst | WeasyPrint | LaTeX |
|---|---|---|---|
| Install | one binary (`brew install typst`, `cargo`, GitHub release) | Python + Pango + cairo stack | TeX Live, gigabytes |
| Line breaking | Knuth–Plass for justified text, `linebreaks: "optimized"` for ragged | first-fit, visibly worse justification | Knuth–Plass (the original) |
| Hyphenation | patterns for cs, sk, de, pl, fr, … (checked: cs, sk, de, en, pl) | Pyphen, also fine | best |
| Widows, orphans, runts | `text(costs: (widow, orphan, runt, hyphenation))` | `widows`/`orphans` only | yes |
| Keep with next / together | `block(sticky: true)`, `block(breakable: false)` | `break-after: avoid` | yes |
| CMYK | `cmyk()`, written as DeviceCMYK (`k` operator, checked) | `device-cmyk()` only in recent versions | yes |
| Bleed, TrimBox | `page(bleed:)` (new in 0.15) writes TrimBox; **no BleedBox** | `bleed`, `marks`, Trim+BleedBox | with packages |
| Tagged PDF, PDF/UA-1, PDF/A | tagged by default, `--pdf-standard ua-1,a-2a,…` | PDF/UA, PDF/A | partly |
| Bookmarks, links | headings → bookmarks, `link`, clickable `outline` | yes | hyperref |
| Look at the result | `typst compile --format png` | needs a PDF renderer | needs a PDF renderer |
| Column balancing | **no** (documented as planned) | yes (`column-fill`) | multicol |

Typst wins on typography quality (the reason a designer would sign the PDF off), install size,
and on self-checking: any agent can render pages to PNG without a PDF viewer. Its two gaps,
BleedBox and column balancing, are closed by this skill (sections 3 and 5). WeasyPrint would
win on print boxes and lose on justification and hyphenation, which matter on every line.
LaTeX is too heavy to ask a designer to install.

The Python side stays standard library only (3.9+, also macOS `/usr/bin/python3`). Typst is an
external program the script looks for. When it is missing, `build` still writes `OUT.typ`, prints
the exact install commands and exits with code 3.

## 2. Two targets from one source

| | `--target print` | `--target screen` |
|---|---|---|
| Page | trim + bleed (default `document.bleed_mm`, 3 mm), optional crop marks | trim size, no bleed, no marks |
| Boxes | MediaBox, **TrimBox** (Typst), **BleedBox** (added by `pdfbox.py`) | MediaBox only |
| Margins | inside/outside alternate (facing pages, page 1 is a recto) | single pages: inside = left on every page |
| Colour | CMYK from styles.json, text black 0/0/0/100 | RGB (formula in section 6) |
| Images | placed as given; RGB images and < 300 ppi reported | downsampled to 150 ppi (`sips`, if present), RGB |
| Links | TOC entries only (internal; no web links in a file for the printer) | URLs, e-mails and TOC entries clickable |
| Bookmarks | yes (harmless) | yes |
| Standard | plain PDF 1.7, tagged | PDF/UA-1 + PDF/A-2a, falling back to UA-1, then to tagged PDF; the report says which |
| Designer notes (`@pokyn`) | left out and listed (`"pdf": true` on the style keeps them, with a warning) | same |

## 3. Print: bleed, trim, marks, boxes

- The page is set with `page(width: trim, height: trim, bleed: ext)`. Typst then makes the
  MediaBox `trim + 2 × ext` and writes the TrimBox. Margins are measured from the trim edge.
- `ext` = the bleed, or with `--marks` the bleed plus the slug for the marks
  (bleed + 6 mm). Crop marks are drawn in the slug: 0.25 pt, Registration colour
  (100/100/100/100), starting at the bleed distance from the trim corner, 5 mm long. They are
  wrapped in `pdf.artifact`, so readers of the tags ignore them.
- **BleedBox.** Typst has no parameter for it. `pdfbox.py` appends an **incremental update**: the
  original bytes stay untouched, each page object is rewritten once with
  `/BleedBox [trim ± bleed]` (clipped to the MediaBox), and a new xref section points back to the
  old one with `/Prev`. This is pure Python (zlib for streams); it reads classic xref tables,
  which Typst writes, and refuses xref streams with a clear message. A test builds a minimal
  PDF by hand, updates it and parses the result.
- Backgrounds that touch the edge (`bg=` colour, `bgimage=` picture on a story) are drawn to the
  bleed edge, never into the slug.

## 4. Colour

- Every colour comes from `styles.json` `colors` (CMYK 0–100). Text without a colour is
  `cmyk(0, 0, 0, 100)`: pure K, no rich black on text.
- The report scans every content stream of the finished PDF and counts the colour settings of
  text and vector shapes by colour space, named: `CMYK`, `RGB`, `Gray`, `ICC-based RGB (sRGB)`
  (the profile's own description), `Separation (Gold)` … In the print target anything that is
  not CMYK is a warning (Typst's screen colours are ICC-based sRGB).
- Placed RGB images (PNG, RGB JPEG) cannot be converted without a colour-managed tool; they are
  listed as warnings. CMYK JPEGs pass through unchanged (Typst ≥ 0.14).
- **Not guaranteed: PDF/X, output intent, preflight.** Typst has no PDF/X mode. The print PDF is
  CMYK with correct boxes and embedded fonts, which most printers accept, but it is not a
  certified PDF/X file. With `--icc PROFILE.icc --output-condition "FOGRA39"` the post-processor
  embeds the profile as an `/OutputIntents` entry (GTS_PDFX) in the same incremental update; it
  still does not claim PDF/X conformance. For a guaranteed file:
  - **Acrobat Pro:** Print Production → Preflight → "Convert to PDF/X-4" (or X-1a), choose
    the printer's profile (FOGRA39 / FOGRA51 / PSO Coated v3), fix what it reports.
  - **Ghostscript** (if installed): `gs -dPDFX -dBATCH -dNOPAUSE -sDEVICE=pdfwrite
    -sColorConversionStrategy=CMYK -sOutputICCProfile=PROFILE.icc -sOutputFile=out-x.pdf
    PDFX_def.ps OUT.pdf` (PDFX_def.ps edited to name the profile). Check the result in a
    preflight tool; Ghostscript re-writes the file and can change fonts.
  - Or ask the printer to preflight it: most will.

## 5. Layout from styles.json

Same keys as the IDML builder (`references/tagged-text.md`). Mapping:

| styles.json | Typst |
|---|---|
| `width_mm`, `height_mm`, `margins_mm` | `page(width, height, margin: (inside, outside, top, bottom), binding: left)` |
| `columns`, `gutter_mm`, story `cols=` | `columns(n, gutter)` per run of paragraphs |
| `font`, `style`, `size` | `text(font, weight, style, size)`; style names map to weights (Light 300, Regular 400, Medium 500, Bold 700, …) |
| `lead` | exact baseline-to-baseline distance: `text(top-edge: lead, bottom-edge: "baseline")`, `par(leading: 0pt)` – the InDesign model, where leading sits above the line |
| `sb`, `sa` | weak vertical space `sa + sb` between paragraphs (InDesign adds them; dropped at the top of a column like Typst's weak spacing) |
| `just` | `par(justify:)` + `align`; `FullyJustified` is treated as `LeftJustified` (warned) |
| `fi`, `li`, `ri` | `par(first-line-indent)`, `pad(left, right)`; negative `fi` only in lists |
| `hyph` | `text(hyphenate:)` |
| `keepnext` | `block(sticky: true)` |
| `keepall` | `block(breakable: false)` |
| widows/orphans | Typst's default costs (equivalent to InDesign keep 2/2) |
| `caps`, `track`, `color` | `upper()`, `text(tracking: track/1000 em)`, `text(fill:)` |
| `span` | the paragraph runs full width; the columns before it are **balanced** (below) |
| `start` | `pagebreak()`, `pagebreak(to: "odd")`, `colbreak()` |
| `list: bullet/number` | `list`/`enum`, marker in a box of width `-fi`, body at `li` |
| `tabs`, `lead_tab` | tab stops emulated with a grid of cells (below) |
| `balance` | balanced lines (below) |
| `no_runts` | `text(costs: (runt: 500%))` |
| `folio` | page foreground: template with `#` = page number, `outer-vertical` (rotated, at the outer trim edge, centred) or `bottom-outside` |

Story options: `cols`, `lang`, `master=none` (no folio), `frame=top:MM` / `frame=bottom:MM`
(text block only MM high, at the top or bottom of the type area), `valign=bottom|center`,
`pages=N` (minimum pages, see below), and PDF-only `bg=Swatch`, `bgimage=FILE`, `toc=DEPTH`
(syntax in `tagged-text.md`, PDF-only options in `pdf-options.md`).

Decisions worth knowing:

- **Every story starts on a new page**, as each story has its own frames in the IDML.
  `pages=N` is a minimum: the script lays the document out, reads where each story starts, and
  adds empty pages so the page plan matches the IDML (covers, inside covers). Doing it inside
  Typst with `context` does not converge, so it is a layout pass driven from Python (the same
  loop as the column balancing; each pass is one `typst eval`).
- **First baseline.** InDesign puts the first baseline at the font's ascent below the frame top
  (`AscentOffset`). With the leading-above-the-line model the top margin is reduced by
  `lead − 0.75 × size` of the body style, so the first baseline lands where InDesign puts it.
- **Baseline grid.** Not enforced, same as the IDML (whose styles do not align to the grid). The
  exact leading model keeps body text on a `lead` rhythm whenever `sb`/`sa` are multiples of it,
  as in both presets. Headings with their own leading step off the grid, as in InDesign.
- **Column balancing.** Typst fills column 1 to the bottom before column 2. A spanning heading
  in the middle of a 2-column story would come after a full first column. The generator splits
  the story into runs at every spanning paragraph and wraps each run in `pp-balanced`, which
  measures the run at column width and gives the columns block the height `h / n` rounded up to
  whole lines, continued across page breaks when the run is long. A widow/orphan move can make
  the last column one line too long; the block would then overflow. So each run ends with a
  marker inside the columns and one after the block; the build script reads both positions
  (`typst eval`) and gives an overflowing run one more line, until nothing overflows (usually
  no extra pass is needed). The last run of a story is balanced too
  (`"pdf": {"balance_last_page": false}` gives the InDesign behaviour: column 1 fills first).
- **Tabs.** Typst has no tab stops. A paragraph whose style has `tabs` is laid out as a row of
  cells: a left stop starts a cell at its position, a right stop ends the current cell there with
  the segment pushed right. Text wraps inside its cell, which is what a TOC with long titles
  needs. Tabs in a style without stops become a 1 em space.
- **TOC.** `=== Contents | toc=2` makes Typst build the table of contents from the headings
  (`h1` → level 1, …, up to the depth), styled with `toc1`/`toc2`: the title in the first stop's
  cell, the page number at the last stop. Entries are links. Headings of `master=none` stories
  (covers) and of the TOC story itself are bookmarked but not listed. Manual `@toc1` paragraphs
  still work, through the tab emulation.
- **Headings** (`h1`–`h6`) become real Typst headings: bookmarks, TOC entries and `H1…H6` tags.
  Their semantic level never skips (an `h3` right after an `h1` is tagged as level 2), because
  PDF/UA forbids skipped levels; the look stays the `h3` style.

### Balanced lines (`balance`)

Typst has no `text-wrap: balance`. `pp-balance` does what browsers do: it measures the
paragraph at full width, then binary-searches (10 steps) the narrowest width that keeps the same
number of lines, and sets the paragraph in a block of that width, aligned like the style
(a right-aligned heading stays flush right). Same result as InDesign's *Balance Ragged Lines* for
2–3 line headings; for long paragraphs the search costs ten layouts, so it is only applied to the
styles that ask for it (headings, lead, quotes, captions by default, as in the IDML).

## 6. Screen colour

`rgb = 255 × (1 − C) × (1 − K)` (same for M→G, Y→B). Simple and predictable, but brighter
than print for strong cyan and blue. A brand colour can be fixed per swatch in styles.json:
`"pdf": {"rgb": {"Accent": "#1a4f9c"}}`.

## 7. Typography mapping

The characters come from the shared `typography.py`, exactly as in the IDML:

- U+00A0 and U+202F go into the Typst source as they are; Typst does not break at either.
- **Escaping.** All text is written as Typst *string literals* (`#"…"`), never as markup. Only `\`
  and `"` need escaping there (plus control characters), so `#`, `*`, `_`, `$`, `@`, `<`, `[`,
  `]`, `` ` ``, `=`, `-`, `+`, `/`, `//`, `~`, `'` and URLs are always literal, at line start or
  anywhere. (Escaping markup character by character would be fragile: `//` starts a comment,
  `~` is a no-break space, `https://` becomes a link.) A test round-trips every special character
  through `typst eval`.
- U+2028 (`<br>`) → `linebreak()`.
- `nb` spans (phone numbers, short URLs, e-mails, `s. r. o.`) → `box()`: never broken.
- `url` spans → `text(hyphenate: false)` with a zero-width space after each single `/`, so long
  URLs wrap only after a slash. In the screen target URLs and e-mails become links.
- Hyphenation: `text(lang:, region:, hyphenate:)` per story. **Not available:** Typst has no
  setting for the minimum characters before/after a hyphen (`hyphenate_min` in
  `languages.toml`); its patterns use their own minimums (Czech may leave 2 letters).
  Hyphenation is made 50 % more expensive than Typst's default to compensate.
- Justification: `par(justification-limits: (spacing: (min: 80%, max: 133%), tracking:
  (min: -0.01em, max: 0.01em)))` – a little letter-spacing before big word gaps, as InDesign's
  85/100/125 word spacing with a small letter-spacing range would.
- Straight quotes are already typographic after `typography.py`; Typst's smart quotes are off.
- Optical margin alignment: Typst's `overhang` (default on).

## 8. Fonts

- Before compiling, the script lists what Typst can see (`typst fonts --variants`, plus
  `--font-path` folders) and checks every family × weight × style the document needs. A
  missing one stops the build with the exact name and the folders searched. Typst itself would
  only warn and substitute, which the skill never allows.
- After compiling, the report lists the embedded fonts from the PDF (all subset: `ABCDEF+Name`).
  A font that was not asked for means a glyph fell back (e.g. U+202F missing in a font); it is
  a warning.
- The error names every style that asks for the missing variant, e.g. `Lipa Agate Low Nar 400
  italic (asked for by character style {i:} in @text)`, so the fix (another font for that
  style, `--font-map`, or `--allow-font-fallback` with the user's agreement) is clear.
- Fonts activated by a font manager (RightFont, Adobe Fonts, FontBase) may sit outside the
  system folders. When a family is missing, the script looks in the usual font-manager places
  – `*.rightfontlibrary/fonts` up to three folders below the home folder, Adobe's
  `CoreSync/plugins/livetype`, `~/FontBase` – reading the family names from the font files
  (standard library), and prints the exact `--font-path` (the folder that holds every cut it
  found). It never adds the folder by itself.
- Font folders are searched in this order: `--font-path`, the styles' `"pdf": {"font_paths"}`,
  the environment variable `PDF_PUBLISHER_FONT_PATHS` (separated by `:`, `;` on Windows), and
  `font_paths = [...]` in `~/.config/pdf-publisher/config.toml` (`$XDG_CONFIG_HOME` if set).
  Machine paths belong in the last two, never in a shared or public preset.
- Licences: check that the font licence allows embedding in a PDF.

## 9. Images

`@img FILE | alt text` is a paragraph with a picture at column width (or full width with a
spanning style `img`). `@img` is part of the shared tagged text: the shared reader gives it as
an image (`tagged.IMAGE`), epub-publisher makes a `<figure>` of it and idml-publisher a
placeholder for the designer. A preset may still define an `img` paragraph style, only to set
`"span": true`; the line reads the same either way. Width and height are
read from the PNG/JPEG header (standard library), so the effective resolution is known before
compiling: print warns under 300 ppi, screen downsamples above 150 ppi. Alt text is required for
PDF/UA.

## 10. What is not guaranteed (say so in every report)

- PDF/X conformance, the output intent and printer preflight (section 4).
- Colour of RGB images in print.
- Overset: Typst always flows on, so there is no overset text. Instead the report compares each
  story's pages with the `pages=N` request and lists stories that grew.
- Hyphenation minimums (section 7) and the baseline grid (section 5).
- Typst warnings are copied into the report; anything there needs a look.
