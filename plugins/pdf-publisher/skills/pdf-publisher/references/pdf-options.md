# PDF options

The shared format is `tagged-text.md`; how every style property maps to Typst is in
`design.md` §5. PDF specifics:

- **Every story starts on a new page**, as in the IDML. `pages=N` is a minimum: empty pages
  are added, as the IDML allocates them; a story that needs more pages grows, and the report
  lists it.
- PDF-only story options: `bg=Swatch` – page background colour to the bleed edge;
  `bgimage=FILE` – a picture filling the page to the bleed edge (cover); `toc=DEPTH` – a table
  of contents from the headings, after the story's own paragraphs.
- `h1`…`h6` → real headings: PDF bookmarks, TOC entries, `H1`… tags.
- `@img FILE | alt text` – a picture at column width (full width when the styles give `img`
  `"span": true`). The alt text is required for an accessible (PDF/UA) screen PDF.
- `<tab>` jumps to the style's next tab stop (`tabs`), or is a 1 em space in a style without
  tab stops.
- `document.title` is the PDF title (else `--title`, else the first heading).
- Per paragraph style, `"pdf": false` leaves a style out; `"pdf": true` keeps one left out by
  default (`pokyn`, designer notes).

## The "pdf" section of styles.json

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
