# EPUB details

## Package

```
mimetype                      "application/epub+zip", first, stored (not compressed), no extra field
META-INF/container.xml        → OEBPS/content.opf
OEBPS/content.opf             metadata, manifest, spine
OEBPS/nav.xhtml               EPUB 3 table of contents (h1/h2) + landmarks
OEBPS/toc.ncx                 the same for EPUB 2 readers
OEBPS/css/book.css            generated from styles.json
OEBPS/text/s01.xhtml …        one file per === story
OEBPS/text/cover.xhtml        with --cover
OEBPS/images/cover.jpg        with --cover (properties="cover-image")
OEBPS/images/i01-name.jpg …   images from @img lines
```

- **Metadata:** `dc:identifier` (`--id`, else `urn:uuid:` derived from title + author, so a
  rebuild is the same book), `dc:title`, one `dc:language` per language used (the document
  language first), `dc:creator` (`--author`), `dcterms:modified` (now, or
  `SOURCE_DATE_EPOCH`).
- **Accessibility** (schema.org, EPUB Accessibility 1.1), computed from the content:

  | property | value |
  |---|---|
  | `accessMode` | `textual`, plus `visual` when there is a cover or an image |
  | `accessModeSufficient` | `textual`; `textual,visual` when an image has no alt text |
  | `accessibilityFeature` | `structuralNavigation`, `tableOfContents`, `readingOrder`, plus `alternativeText` when every image (and the cover) has alt text |
  | `accessibilityHazard` | `none` |
  | `accessibilitySummary` | one English sentence that says the above |

  Replace any of them in `"epub": {"accessibility": {…}}` (a string or a list of strings), for
  example a summary in the book's language. Check the claims when the book has tables, maths
  or images whose alt text is only a caption.
- **Reproducible:** with `SOURCE_DATE_EPOCH` set, the same input gives the same bytes (zip
  dates are fixed).

## Paragraph style → CSS

`_base` goes on `body`; every other style becomes `tag.key { … }` with the properties of its
`based` chain resolved (children win). Sizes are relative to the `_base` size, so the reader's
font-size setting still works.

| styles.json | CSS |
|---|---|
| `font` | `font-family: "Family", serif` (or `sans-serif` when the name looks like a sans) |
| `style` | `font-weight` (Light 300 … Medium 500 … Bold 700 … Black 900), `font-style: italic` |
| `size` | `font-size: size/base em` |
| `lead` | `line-height: lead/size` (unitless) |
| `just` | `text-align: left/right/center/justify` |
| `sb`, `sa` | `margin-top`, `margin-bottom` in em of the style's own size |
| `li`, `fi`, `ri` | `margin-left`, `text-indent`, `margin-right` (in lists `li` becomes the list's `padding-left`, `fi` is dropped – the marker hangs) |
| `hyph` | `hyphens: auto` / `manual` (with `-webkit-` and `-epub-` prefixes) |
| `caps`, `track` | `text-transform: uppercase`, `letter-spacing` |
| `color` | CMYK swatch converted to RGB (override in `epub.colors`) |
| `keepnext`, `keepall` | `break-after: avoid`, `break-inside: avoid` (+ `page-break-*`) |
| `start: NextPage` | `break-before: page` |
| `list`, `bullet` | `<ul>`/`<ol>`; `list-style-type: "•  "` with `disc` as fallback |
| balance / no_runts | `text-wrap: balance` / `text-wrap: pretty` – the same decision as the IDML (`tagged.wrap`) |
| `span`, `tabs`, `lead_tab` | ignored |

`body` also gets `orphans: 2; widows: 2`.

## Character style → CSS

`span.key` (`span.b.nb` for `b+nb`): `style`, `font`, `size`, `color` as above; `position`
superscript/subscript → `vertical-align` + `font-size: 0.7em`; `caps` → uppercase or
small caps; `nobreak` and the `nb` key → `white-space: nowrap`; `no_language` and the `url` key
→ `hyphens: none`. Long URLs also get `<wbr/>` after each single `/`.

## The "epub" section of styles.json

```jsonc
"epub": {
  "align":  {"RightAlign": "LeftAlign"},     // map alignments in every style (print → screen)
  "styles": {"h1": {"just": "CenterAlign"}},  // override properties of single styles (after align)
  "accessibility": {"accessibilitySummary": "…"},
  "fonts":  {"Urban Grotesk": "\"Urban Grotesk\", \"Helvetica Neue\", Arial, sans-serif"},
  "colors": {"Accent": "#1a4d8f"},          // instead of the CMYK conversion
  "toc_title": "Obsah",                     // default: by document language
  "css": "p.text { text-indent: 1em; }"     // appended to book.css (string or list of lines)
}
```

Fonts are not embedded (a licence question for every font); the reader uses the stack.

Both presets have an `"epub"` section: the square annual-report preset maps its print fonts
(Lipa Agate, Urban Grotesk) to serif and system-sans stacks and turns its right-aligned
headings and blocks left-aligned (`"align": {"RightAlign": "LeftAlign"}`), which reads better
on a narrow screen. Use the same keys in the styles file of a job.

## Checking

- The tests check the zip structure, well-formed XML, manifest = files, navigation links to
  existing ids, `lang` attributes, CSS classes, and the typography characters.
- `epubcheck` (the reference validator, Java) runs in the tests when it is on the PATH or
  `EPUBCHECK` points to its jar; otherwise that test is skipped and the test output says so.
  To enable it on a Mac: `brew install epubcheck` (Homebrew brings Java with it). Elsewhere,
  install Java and download the jar from the W3C epubcheck releases, then
  `export EPUBCHECK=/path/to/epubcheck.jar`.

## Tagged text in the EPUB

The shared format is `tagged-text.md`. EPUB specifics:

- A story → one XHTML file (`text/s01.xhtml`, …), a new page in the reader. `lang=` sets the
  file's `lang` / `xml:lang`; every language used also goes into the OPF as `dc:language`.
  The print options (`cols`, `pages`, `frame`, `valign`, `master`) are ignored.
- The story name without its leading number ("02 Projekty" → "Projekty") is the TOC entry of a
  story that has no `h1`/`h2`.
- `h1`…`h6` → `<h1>`…`<h6>`; `h1` and `h2` make the table of contents (an `h2` nests under the
  `h1` before it in the same story only). List items → `<ul>`/`<ol>`; everything else → `<p>`.
  Each element gets `class="key"`.
- Inline tags → `<span class="key">`; nested tags give one span with both classes, and a
  combined style `b+nb` becomes the selector `span.b.nb`.
- `@img`: the image is copied into the book (`.jpg .png .gif .svg .webp`) as
  `<figure><img alt="…"/></figure>`, with a following `@foto`/`@caption` as `<figcaption>`.
  A missing alt text is a warning (and changes the accessibility metadata); a missing file
  stops the build with the line number.
- `<br>` → `<br/>`; `<tab>` → `<span class="tab">` (an em space with a minimum width).
- From styles.json the EPUB reads `document.language`, `document.title`, `typography`, the
  paragraph and character styles, `aliases`, `colors` and the `"epub"` section (above); page
  size, the fonts table, folio and tabs are for print.
