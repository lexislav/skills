# Tagged text and styles.json

One `text.txt` and one `styles.json` serve every publisher skill: idml-publisher (InDesign /
Affinity), epub-publisher and pdf-publisher. This page is the shared format. What one output
does on top of it is in that skill's own notes:

| Skill | Its own notes |
|---|---|
| idml-publisher | `references/idml-notes.md` |
| epub-publisher | `references/epub.md` (and the `"epub"` section of styles.json) |
| pdf-publisher | `references/pdf-options.md` (and the `"pdf"` section), `references/design.md` |

## text.txt

```
# comment (ignored)
=== 02 Projekty | cols=2 lang=de
@h1 Heading<br>second line
@text Body with {b:bold}, {i:italic}, {accent:colour}, {sup:*} and <tab> tabs.
@img photos/chapel.jpg | The chapel after the repair, seen from the south
@foto The chapel after the repair.
```

- `=== Name | options` starts a story: its own text frames in the IDML, its own file (a new
  page in the reader) in the EPUB, its own pages in the PDF.
- `@key text` – one paragraph; `key` is a key from `paragraph_styles` (or `aliases`).
  - `h1`…`h6` are headings: the table of contents in the EPUB, bookmarks and the TOC in the PDF.
  - A style with `"list": "bullet"` or `"number"` (also through `based`) is a list item;
    consecutive items form one list.
- `@img path | alt text` – a picture. The path is relative to `text.txt`. **Write the alt
  text**: it is what a screen reader says, and accessible EPUB and PDF/UA need it. A `@foto`
  (or `@caption`) paragraph right after it is its caption.
- Inline tags `{key:…}` – any key from `character_styles` (`b`, `i`, `accent`, `nb`…). Tags
  can nest; a combined style such as `b+nb` is used when styles.json has it.
- `<br>` – a forced line break (U+2028); `<tab>` – a tab.
- **Typography is added by the build** (no-break spaces, quotes, dashes; see
  `typography.md`). Don't type no-break spaces by hand.

### Story options

| Option | Meaning | IDML | EPUB | PDF |
|---|---|:-:|:-:|:-:|
| `lang=de` | language of the story: its typography rules, hyphenation and language tag | ✔ | ✔ | ✔ |
| `cols=N` | columns (default `document.columns`) | ✔ | – | ✔ |
| `pages=N` | pages for the story (IDML: allocated, default estimated; PDF: a minimum) | ✔ | – | ✔ |
| `frame=top:MM` / `frame=bottom:MM` | text only MM high at the top / bottom of the type area | ✔ | – | ✔ |
| `valign=bottom\|center` | vertical position of the text | ✔ | – | ✔ |
| `master=none` | no master page / no folio (covers) | ✔ | – | ✔ |
| `bg=Swatch`, `bgimage=FILE`, `toc=DEPTH` | page background, cover picture, generated TOC | – | – | ✔ |

An output ignores the options it does not use, so one file serves all of them.

## styles.json

```jsonc
{
  "document": {
    "width_mm": 215, "height_mm": 215,
    "margins_mm": {"top": 17, "bottom": 17, "inside": 17, "outside": 17},
    "columns": 2, "gutter_mm": 9, "bleed_mm": 3,
    "baseline_pt": 13,            // baseline grid
    "chars_per_page": 3300,       // page estimate for a full-width page (IDML)
    "language": "cs",             // language code (languages.toml); overridable with --lang
    "title": "…"                  // optional; EPUB and PDF metadata
  },
  "fonts":  {"Family": {"Regular": "PostScriptName-Regular", "Bold": "…"}},
  "colors": {"Swatch name": [C, M, Y, K]},
  "default_style": "text",
  "typography": {…},              // language rule options, see typography.md
  "paragraph_styles": {
    "_base": {…},                 // required root; all others are based on it
    "key": {"name": "Visible name", …properties…}
  },
  "aliases": {"perexk": "perex"},
  "character_styles": {"b": {"name": "Tučné", "style": "Bold"}, "b+nb": {…}},
  "folio": {"style": "folio", "template": "{blue:/} # {red:/}",   // # = page number
            "placement": "outer-vertical" | "bottom-outside", "offset_mm": 8},
  "epub": {…}, "pdf": {…}         // settings for one output only (see that skill's notes)
}
```

Paragraph style properties (pt unless noted):

| Key | Meaning |
|---|---|
| `based`, `next` | parent / next style key |
| `font`, `style`, `size`, `lead` | family, font style name, size, leading |
| `just` | `LeftAlign`, `RightAlign`, `CenterAlign`, `LeftJustified`, `FullyJustified` |
| `sb`, `sa`, `fi`, `li`, `ri` | space before/after, first-line / left / right indent |
| `hyph` | hyphenation on/off |
| `keepnext` | keep with next N lines; `keepall` keep all lines together |
| `caps`, `track` | all caps, tracking (1/1000 em) |
| `span` | span all columns |
| `start` | `Anywhere`, `NextColumn`, `NextFrame`, `NextPage`, `NextOddPage` |
| `color` | swatch name from `colors` (or Black/Paper) |
| `list` | `bullet` (with `bullet` char) or `number` |
| `tabs` | `[[alignment, position], …]`; position may be `"text_width-40"`, `"col_width"` |
| `lead_tab` | insert a tab at the start of each paragraph (right-aligned TOC titles) |
| `balance`, `no_runts` | override balanced lines / no runts for this style (see `typography.md`) |
| `epub`, `pdf` | `false` leaves the style out of that output; `true` keeps a style that output leaves out by default (designer notes `pokyn`; in the EPUB also `toc1`, `toc2`, `folio`) |

Character style properties: `style`, `font`, `size`, `color`, `position`
(`OTSuperscript`, `Superscript`, `Subscript`), `caps`, `nobreak`, `no_language`.
`nb` (no break) and `url` (no language) are created when missing – the typography rules use
them.
