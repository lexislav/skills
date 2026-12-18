# Tagged text and styles.json (PDF)

The same files as idml-publisher and epub-publisher: one `text.txt` and one `styles.json` serve
every output. This page lists what the PDF reads, and the few PDF-only additions.

## text.txt

```
# comment (ignored)
=== 00 Cover | master=none valign=bottom bg=Accent bgimage=cover.jpg pages=2
@h1 Annual report<br>2025
=== 01 Contents | cols=1 toc=2
@h1 Contents
=== 02 Projekty | lang=de cols=2
@h1 Heading
@text Body with {b:bold}, {i:italic}, {accent:colour}, {sup:*} and <tab> tabs.
@img photos/chapel.jpg | The chapel after the repair, seen from the south
```

- `=== Name | options` starts a story. **Every story starts on a new page**, as in the IDML.
  Options:
  - `cols=N` – columns (default `document.columns`).
  - `lang=de` – language of the story: typography rules, hyphenation, and the language tag in
    the PDF.
  - `master=none` – no folio on these pages (covers).
  - `frame=top:MM` / `frame=bottom:MM` – the text sits in a block MM high at the top or bottom
    of the type area; `valign=bottom|center` – vertical position of the text.
  - `pages=N` – at least N pages (empty pages are added, as the IDML allocates them). A story
    that needs more pages grows; the report lists it.
  - PDF only: `bg=Swatch` – page background colour to the bleed edge; `bgimage=FILE` – picture
    filling the page to the bleed edge (cover); `toc=DEPTH` – a table of contents from the
    headings, after the story's own paragraphs.
- `@key text` – one paragraph; `key` is a key from `paragraph_styles` (or `aliases`).
  - `h1`…`h6` → real headings: PDF bookmarks, TOC entries, `H1`… tags.
  - a style with `"list": "bullet"` or `"number"` → a list; consecutive items are one list.
  - `@img FILE | alt text` (shared with epub-publisher) – a picture at column width (full width when the
    styles give `img` `"span": true`). FILE is relative to `text.txt`. The alt text is
    required for an accessible (PDF/UA) screen PDF.
- Inline tags `{key:…}` – any key from `character_styles`; nested tags combine.
- `<br>` forced line break; `<tab>` jumps to the style's next tab stop (`tabs`), or is a 1 em
  space in a style without tab stops.
- Typography (no-break spaces, quotes, dashes) is added by the builder – don't type it by hand.

## styles.json

Everything idml-publisher reads (page size, margins, columns, gutter, bleed, fonts, CMYK
colours, paragraph and character styles, folio) is used; the mapping of every property to the
PDF is in `design.md` §5. In addition:

- `document.title` – the PDF title (else `--title`, else the first heading).
- per paragraph style: `"pdf": false` leaves a style out; `"pdf": true` keeps a style that is
  left out by default (`pokyn`, designer notes).
- `"pdf": {…}` – PDF-only settings, all optional:

```jsonc
"pdf": {
  "title": "…", "author": "…", "keywords": "…",
  "font_paths": ["~/Fonts/Job"],                  // extra folders Typst searches (job-specific;
                                                   // your own machine's folders: ~/.config/pdf-publisher/config.toml)
  "font_map": {"Urban Grotesk": "Other Family"},   // family names that differ in Typst
  "rgb": {"Accent": "#1a4f9c"},                    // screen colour of a swatch (else converted)
  "balance_last_page": true                        // balance the columns at the end of a story
}
```
