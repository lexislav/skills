# Tagged text and styles.json (EPUB)

The same files as idml-publisher. This page lists what the EPUB uses; the print-only parts are
ignored, so one `text.txt` and one `styles.json` serve both outputs.

## text.txt

```
# comment (ignored)
=== 02 Projekty | lang=de
@h1 Heading<br>second line
@text Body with {b:bold}, {i:italic}, {accent:colour}, {sup:*} and <tab> tabs.
```

- `=== Name | options` starts a story → one XHTML file (`text/s01.xhtml`, …), a new page in
  the reader. Options used by the EPUB:
  - `lang=de` – language of the story: the `lang` / `xml:lang` of its file, its typography
    rules and its hyphenation. Every language also goes into the OPF as a `dc:language`.
  - The print options (`cols`, `pages`, `frame`, `valign`, `master`) are ignored.
- The story name without its leading number ("02 Projekty" → "Projekty") is the table of
  contents entry of a story that has no `h1`/`h2`.
- `@key text` – one paragraph; `key` is a key from `paragraph_styles` (or `aliases`).
  - `h1`…`h6` → `<h1>`…`<h6>`; `h1` and `h2` make the table of contents (an `h2` nests under
    the `h1` before it in the same story).
  - a style with `"list": "bullet"` or `"number"` (also through `based`) → `<li>`; consecutive
    items are grouped into one `<ul>` / `<ol>`.
  - everything else → `<p>`.
  - Each element gets `class="key"`.
- Inline tags `{key:…}` – any key from `character_styles` → `<span class="key">`. Nested tags
  give one span with both classes (`<span class="b nb">`); a combined style `b+nb` in
  styles.json becomes the CSS selector `span.b.nb`.
- `@img path | alt text` – an image (EPUB only). The path is relative to the text file; the
  image is copied into the book (`.jpg .png .gif .svg .webp`) and becomes
  `<figure><img alt="…"/></figure>`. A `@foto` (or `@caption`) paragraph right after it becomes
  the `<figcaption>`. **Write the alt text**: the build warns when it is missing, and the
  accessibility metadata then says not every image has a text alternative. A missing file
  stops the build with the line number. idml-publisher turns `@img` into a placeholder
  paragraph for the designer (`@pokyn`, or the default style) and lists it in its report.
- `<br>` → `<br/>`; `<tab>` → `<span class="tab">` (an em space with a minimum width).
- Typography (no-break spaces, quotes, dashes) is added by the builder – don't type it by hand.

## styles.json

The keys the EPUB reads (everything else, e.g. page size, CMYK fonts table, folio, tabs, is
for the print):

- `document.language`, `document.title` (optional; else `--title`, else the first `h1`)
- `typography` – the same options as for print (described in idml-publisher's `references/typography.md`)
- `paragraph_styles`, `character_styles`, `aliases`, `colors`
- `"epub": {…}` – EPUB-only settings (fonts, colours, alignment and per-style overrides,
  accessibility metadata, extra CSS), see `references/epub.md`
- per paragraph style: `"epub": false` leaves a style out, `"epub": true` keeps a style that is
  left out by default (`pokyn`, `toc1`, `toc2`, `folio`).
