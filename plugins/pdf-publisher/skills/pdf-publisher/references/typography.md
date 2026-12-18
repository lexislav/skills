# Typography per language

`scripts/typography.py` applies two layers:

1. **Common rules** for every language in `languages/languages.toml`, ported from the Station0
   CMS.
2. **Extras** from `languages/<code>/rules.toml`: regex rules whose examples run as tests.
   Czech has many; see `language-packs.md`.

Shared by idml-, epub- and pdf-publisher: the same rules give the same characters in every output.

Notation: `~` = U+00A0 no-break space (InDesign `~S`); `^` = U+202F fixed no-break space (`~s`).

## Languages

| Code | Quotes | One-letter words | Dash | Digit groups | Number abbreviations | InDesign language |
|---|---|---|---|---|---|---|
| cs | „…“ ‚…‘ | a i k o s u v z | – | ^ (on) | č čl odst písm obr tab kap str s r tel | `$ID/Czech` |
| sk | „…“ ‚…‘ | a i k o s u v z | – | ^ (on) | č čl ods písm obr tab kap str s r tel | `$ID/Slovak` |
| pl | „…” «…» | a i o u w z | – | ~ | nr s str ust pkt tel ul rys tab | `$ID/Polish` |
| de | „…“ ‚…‘ | — | – | ^ | Nr S Abs Tel Abb Tab Kap | `$ID/German: 2006 Reform` |
| fr | «…» “…” | — | – | ^ | n° p art tél fig chap | `$ID/French` |
| en | “…” ‘…’ | — | – | , | No p pp fig ch Tel | `$ID/English: USA` |
| en-gb | ‘…’ “…” | — | – | , | No p pp fig ch Tel | `$ID/English: UK` |
| es | «…» “…” | — | – | ~ | nº pág tel fig cap | `$ID/Spanish` |
| it | «…» “…” | — | – | ^ | n pag tel fig cap | `$ID/Italian` |
| pt | “…” ‘…’ | — | – | ~ | nº pág tel fig cap | `$ID/Portuguese` |
| nl | “…” ‘…’ | — | – | . | nr blz tel fig hfst | `$ID/Dutch: 2005 Reform` |
| hu | „…” »…« | a s | – | ~ | — | `$ID/Hungarian` |
| ru | «…» „…“ | а в и к о с у я | — | ~ | с стр рис табл гл тел № | `$ID/Russian` |
| uk | «…» „…“ | а в з і й о у | — | ~ | с стор рис табл розд тел № | `$ID/Ukrainian` |
| sv | ”…” ’…’ | — | – | ~ | nr s tel fig kap | `$ID/Swedish` |
| fi | ”…” ’…’ | — | – | ~ | nro s puh kuva luku | `$ID/Finnish` |
| da | »…« ›…‹ | — | – | . | nr s tlf fig kap | `$ID/Danish` |

Digit grouping is on by default only for cs and sk. Elsewhere it is off unless enabled with
`"numbers": true`.

The InDesign language names were checked against the language table in Affinity's IDML importer
(`liblibidmlimport.dylib`). Czech and English (USA, UK) also appear in real InDesign exports.
A wrong name silently turns hyphenation off.

A region code (`de-at`) uses its base language. A code missing from the table gets no rules
unless `styles.json` gives at least `quotes`; only the hyphenation language is set.

## Common rules

- **Quotes:** straight quotes become the language's quotes, chosen by context. A quote opens
  after the start of the text, a space, a bracket, a dash or another quote, and closes
  otherwise.
  - An apostrophe between letters becomes `’`.
  - Quotes see across inline tags: `"{b:x}"` gets an opening quote.
- **Ellipsis and dashes:**
  - `...` → `…`, `--` → `–`, `---` → `—`.
  - A spaced hyphen or dash between words becomes `~` plus the language's dash, so a line
    never starts with a dash.
- **No-break spaces** (these only replace spaces that are already there):
  - after one-letter words; two in a row also works: `a~v~Praze`;
  - number + unit, currency or `%`: `5~kg`, `100~Kč`, `25~%`;
  - after `§`;
  - between a number abbreviation and its number: `č.~12`, `Nr.~3`, `p.~7`;
  - ordinals and dates in cs, sk, de: `5.~května`, `1.~1. 2026`. In German only numeric
    dates are bound, because the month name is capitalised.
- **Digit groups:**
  - a number of 5+ digits is split: `1250000` → `1^250^000`;
  - spaces typed between groups of three become the separator.
  - Never touched: 4-digit numbers and years, dates, versions, times, numbers glued to
    letters, `#`, `/` or `-`, and numbers after an ID word (cs/sk: PSČ, IČO, IČ, DIČ, tel.,
    mob., č. ú.).
- **French spacing:** `^` inside « » and before `; ! ?`, and `~` before `:` (but not in times
  like `10:30`). This is the only rule that *inserts* spaces.
- **Left alone:** URLs and e-mails are skipped by all of these rules.

Deliberate differences from Station0:

- Numbers glued to `/` or `-` are never grouped, so bank accounts like `10006-15531111/0100`
  stay intact.
- A unit that is also a one-letter word of the language is not bound to a number. In Czech,
  "2021 s nesmírnou" is a preposition, not seconds.
- Czech and Slovak use the fixed space `^` for thousands (the print convention); the web uses `~`.
- `en-gb` has its own entry with British quote order.

## Options in styles.json

```json
"typography": {
  "numbers": false,          // true / false / "nbsp" / "fixed" / a literal separator
  "quotes": "»«›‹",          // 4 chars, or false
  "words": "ksvzou",         // own one-letter words, or false
  "nbsp": true, "dashes": true, "ellipsis": true, "punctuation": false,
  "rules": false,            // drop the extras from languages/<code>/rules.toml
  "de": {"quotes": "»«›‹"}   // options for one language only (bilingual documents)
}
```

A story in another language: `=== Name | lang=de`. It gets the German rules and the German
language tag: `AppliedLanguage="$ID/German: 2006 Reform"` in the IDML, `lang="de"` in the EPUB
and the PDF.

## Balanced text and line breaking

The decision which styles get what is shared (`tagged.py`); each output writes it its own way.

| Setting | Default styles | IDML (InDesign) | EPUB (CSS) | PDF (Typst) |
|---|---|---|---|---|
| balanced lines | headings `h1–h3`, `perex`, `quote`, `vyzva`, `foto`, `caption`; never justified styles (the report warns) | Balance Ragged Lines | `text-wrap: balance` | narrowest width that keeps the line count |
| no runt (last line ≥ 2 words) | justified styles and lists | GREP style *No Break* on the last two words | `text-wrap: pretty` | runt cost 500 % |
| good line breaking | all | Adobe Paragraph Composer | `text-wrap: pretty` | Knuth–Plass (justified) / optimized (ragged) |
| hyphenation + language | body; off where `"hyph": false` | Hyphenation, AppliedLanguage; min. 3 letters before and after (2 for de) | `hyphens: auto` + `lang` | `hyphenate` + `lang`; Typst's own minimums |
| widows / orphans | all | keep first / last 2 lines | `orphans: 2; widows: 2` | Typst's widow and orphan costs |
| no-break spans | phones, accounts, e-mails, short URLs | *No Break* character style | `white-space: nowrap` | unbreakable box |

Override per style: `"balance": true/false`, `"no_runts": true/false`.

## Check by eye, per language

- **All:**
  - inch and foot marks (`5'10"`) become quotes;
  - a unit in a different inline style (`5 {b:kg}`) is not bound to its number;
  - quotes are chosen by context, not by pairing, so check nested quotes.
- **cs, sk:**
  - long numbers that are IDs (order or account numbers written without spaces) get grouped
    unless an ID word precedes them; switch off with `"numbers": false`.
- **de:**
  - `3. Januar` is not bound (capitalised month);
  - German also uses »…« in books; set `"quotes": "»«›‹"` when the house style wants it.
- **fr:**
  - check `:` in URLs or times that the rules did not recognise;
  - existing spaces inside « » are replaced.
- **en:**
  - grouping with `,` is off by default; British texts need `en-gb`.
- **ru, uk:**
  - the em dash — is the default dash.

## Czech extras (languages/cs/rules.toml)

| Rule | Example |
|---|---|
| thousands (fixed space) | `31^234^130` |
| postcode, IČO, phone | `110~00`, `006~76~187`, `+420~776~575~114` |
| number + unit, mil./tis. + currency | `120~m2`, `3~mil.~Kč`, `89/2012~Sb.` |
| dates with year | `31.~12.~2025`, `25.~dubna~2021` |
| ordinals, roman ordinals | `29.~ročník`, `II.~etapa` |
| abbreviations and titles | `Ing.~Jan`, `tzv.~fond`, `sv.~Anny` |
| legal forms | `a.~s.`, `z.~s.`, `s.~r.~o.`, `spol.~s~r.~o.`, `v.~o.~s.`, `Dr.~h.~c.` |
| initials | `Ivan M.~Havel` |
| § © † № | `©~2026` |
| dash, slash, & not at line start | `Praha~– Brno`, `osoba~/ kraj` |
| Praha 1, vložka 70, N 70 | `Praha~1`, `vložka~70` |
| short number + counted word | `598~projektů` |
| no-break spans | phone, bank account, `89/2012`, e-mail, short URL |
| normalize | `„ano”` → `„ano“`, `2019-2025` → `2019–2025` |

Not automatic in Czech. Fix these in the text and report each change to the user:

- legal forms written without spaces (`z.s.` → `z. s.`);
- `18-ti leté` → `18leté`, and `2..` → `2.`;
- capitalisation of proper names;
- `photo ©` → `foto ©`;
- footnote markers;
- inconsistent spellings of names: list them, don't guess;
- placeholders (`……… 2026`): keep them visible for the editor.
