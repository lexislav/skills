# IDML notes

IDML = zip. `mimetype` must be the **first entry, stored uncompressed**, content
`application/vnd.adobe.indesign-idml-package`. Then `designmap.xml`, `META-INF/container.xml`,
`Resources/{Styles,Graphic,Fonts,Preferences}.xml`, `MasterSpreads/`, `Spreads/`, `Stories/`,
`XML/BackingStory.xml`. `designmap.xml` lists every part with `<idPkg:… src=…/>` and all story ids
in `StoryList`.

## Text

- Paragraph end = `<Br/>` after the last `<Content>` of the paragraph (not after the last paragraph
  of a story).
- Forced line break = U+2028 inside `<Content>`. Tab = literal `\t`.
- Auto page number = processing instruction `<?ACE 18?>` inside `<Content>`.
- Hidden characters as Unicode in `<Content>`:
  - U+00A0 Nonbreaking Space (InDesign `~S`, flexes in justified text)
  - U+202F Nonbreaking Space Fixed Width (`~s`) – thousands separator
  - U+200B Discretionary Line Break – wrap points in URLs
  - U+2011 nonbreaking hyphen, U+00AD discretionary hyphen, U+2009 thin space
- Every range is `ParagraphStyleRange` → `CharacterStyleRange`; reference styles by `Self`
  (`ParagraphStyle/Name`, `CharacterStyle/Name`). Non-ASCII style names are fine.

## Styles

- `BasedOn` and `Leading`, `AppliedFont`, `TabList`, `BulletChar` live in `<Properties>`;
  everything else is an attribute. `BasedOn type="object"` for a style reference.
- Language: `AppliedLanguage="$ID/Czech"`; `$ID/[No Language]` disables hyphenation and spelling.
- Keep options: `KeepWithNext` (lines), `KeepLinesTogether` + `KeepFirstLines/KeepLastLines`,
  `KeepAllLinesTogether`, `StartParagraph`.
- Span columns: `SpanColumnType="SpanColumns" SpanSplitColumnCount="All"`.
- Numbered lists need `<NumberingList Self="NumberingList/$ID/[Default]" …/>` in designmap.
- Text frames reference `ObjectStyle/$ID/[Normal Text Frame]` – define it (and `[None]`,
  `[Normal Graphics Frame]`) in `RootObjectStyleGroup`.

## Geometry

- Units are points. Spread origin is at the binding/centre: right page
  `ItemTransform="1 0 0 1 0 -H/2"`, left page `… -W -H/2`; frames use spread coordinates
  (PathPointArray TL, BL, BR, TR).
- First spread = single right page (`BindingLocation="0"`), then pairs (`BindingLocation="1"`).
- Rotated frame (vertical folio reading bottom→top): `ItemTransform="0 -1 1 0 tx ty"`, local
  rect `0 0 length thickness`.
- Threading: `PreviousTextFrame` / `NextTextFrame` ids, same `ParentStory`.

## Known reader differences

- **Affinity**: imports styles, colours, fonts, folios, threading correctly; ignores span columns;
  loading a document from Affinity's scripting interface is denied – open the file in the app instead (macOS: `open -a Affinity file.idml`).
- **InDesign**: a full 27-page annual report built with this generator opens and works (user-confirmed 2026-11). InDesign is not
  installed on this machine, so later checks depend on the user – record findings in `lessons.md`.

## Balanced text in the IDML

How the shared settings (`typography.md`, "Balanced text and line breaking") are written:

- Balance Ragged Lines: `<BalanceRaggedLines type="enumeration">FullyBalanced</BalanceRaggedLines>` in the paragraph style's Properties.
- Composer: `Composer="HL Composer"` (Adobe Paragraph Composer) on every style.
- No runts: an `AllGREPStyles` GREP style applying *No Break* to `(?<=\s)\S{1,12}\s\S{1,12}[[:punct:]]*$`.
- Widows / orphans: `KeepFirstLines="2"`, `KeepLastLines="2"`.

What has been verified:

- The `HL Composer` value and the place of `BalanceRaggedLines` come from real InDesign exports.
- `AllGREPStyles` follows the IDML schema, but none of the exports on hand contained a GREP
  style, so check the first job in InDesign (Paragraph Style Options → GREP Style).
- Affinity may ignore Balance Ragged Lines and GREP styles on import. That is not a bug in the
  file.

## Tagged text in the IDML

The shared format is `tagged-text.md`. IDML specifics:

- Each story gets its own threaded text frames on its own pages. Without `pages=N` the page
  count is estimated from `document.chars_per_page`.
- `span` (span all columns) works in InDesign; Affinity ignores it.
- `@img` becomes a placeholder paragraph `[image: path – alt]` in `@pokyn` (or the default
  style) for the designer, listed in the report.
- The `"epub"` and `"pdf"` sections of styles.json are ignored.
