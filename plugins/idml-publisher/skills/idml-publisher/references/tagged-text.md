# Tagged text and styles.json

## text.txt

```
# comment (ignored)
=== 05 O nadaci | cols=1 pages=2 frame=top:21 valign=bottom master=none
@h1 Heading<br>second line
@text Body with {b:bold}, {i:italic}, {red:colour}, {sup:*} and <tab> tabs.
```

- `=== Name | options` starts a new story (own threaded text frames on its own pages).
  Options:
  - `cols=1|2|…` – columns of this story's frames (default `document.columns`)
  - `pages=N` – number of pages to allocate (default: estimated from `chars_per_page`)
  - `frame=top:MM` / `frame=bottom:MM` – frame only MM high at the top/bottom of the type area
  - `valign=bottom|center` – vertical justification of the frame
  - `master=none` – page without the master (cover, back cover)
- `@key text` – one paragraph; `key` is a key from `paragraph_styles` (or `aliases`).
- Inline tags `{key:…}` – any single key from `character_styles` (`b`, `i`, `red`, `nb`…).
  Tags can nest; the builder picks the combined style (`b+nb`) when it exists, otherwise the
  most specific single one.
- `<br>` forced line break (U+2028), `<tab>` tab.
- `@img path | alt text` is for the EPUB (epub-publisher). Here it becomes a placeholder
  paragraph `[image: path – alt]` in `@pokyn` (or the default style), listed in the report.
- Typography (nbsp etc.) is added by the builder – don't type nbsp by hand.

## styles.json

```jsonc
{
  "document": {
    "width_mm": 215, "height_mm": 215,
    "margins_mm": {"top": 17, "bottom": 17, "inside": 17, "outside": 17},
    "columns": 2, "gutter_mm": 9, "bleed_mm": 3,
    "baseline_pt": 13,            // baseline grid (shown off)
    "chars_per_page": 3300,       // page estimate for a full-width page
    "language": "cs"              // language pack code (languages/<code>/rules.toml); overridable with --lang
  },
  "fonts":  {"Family": {"Regular": "PostScriptName-Regular", "Bold": "…"}},
  "colors": {"Swatch name": [C, M, Y, K]},
  "default_style": "text",        // style of [Normal Text Frame]
  "paragraph_styles": {
    "_base": {…},                 // required root; all others are based on it
    "key": {"name": "Visible name", …properties…}
  },
  "aliases": {"perexk": "perex"},
  "character_styles": {"b": {"name": "Tučné", "style": "Bold"}, "b+nb": {…}},
  "folio": {"style": "folio", "template": "{blue:/} # {red:/}",   // # = page number
            "placement": "outer-vertical" | "bottom-outside", "offset_mm": 8}
}
```

Paragraph style properties (pt unless noted):

| key | meaning |
|---|---|
| `based`, `next` | parent / next style key |
| `font`, `style`, `size`, `lead` | family, font style name, size, leading |
| `just` | `LeftAlign`, `RightAlign`, `CenterAlign`, `LeftJustified`, `FullyJustified` |
| `sb`, `sa`, `fi`, `li`, `ri` | space before/after, first-line / left / right indent |
| `hyph` | hyphenation on/off |
| `keepnext` | keep with next N lines; `keepall` keep all lines together |
| `caps`, `track` | all caps, tracking (1/1000 em) |
| `span` | span all columns (InDesign only; Affinity ignores) |
| `start` | `Anywhere`, `NextColumn`, `NextFrame`, `NextPage`, `NextOddPage` |
| `color` | swatch name from `colors` (or Black/Paper) |
| `list` | `bullet` (with `bullet` char) or `number` |
| `tabs` | `[[alignment, position], …]`; position may be `"text_width-40"`, `"col_width"` |
| `lead_tab` | insert a tab at the start of each paragraph (right-aligned TOC titles) |

Character style properties: `style`, `font`, `size`, `color`, `position`
(`OTSuperscript`, `Superscript`, `Subscript`), `caps`, `nobreak`, `no_language`.
`nb` (No Break) and `url` (No Language) are created automatically if missing – the typography
module uses them.
