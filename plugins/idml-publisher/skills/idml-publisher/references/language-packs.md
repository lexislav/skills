# Language packs (extras)

Every language in `languages/languages.toml` gets the common rules described in
`typography.md`. On top of those, the extra rules for one language live in
`languages/<code>/rules.toml`. Use an ISO 639-1
code (`cs`, `sk`, `pl`, `de`, `en`). The engine is `scripts/typography.py`; the tests are run by
`scripts/test_languages.py`.

## How the rules run

0. The common rules run first: they normalise quotes, dashes and numbers, then add the common
   no-break spaces. The extras run after them, and an extra rule can override a common one.
1. **`[[normalize]]`** runs on the paragraph text before inline tags are parsed. It can change
   the length of the text: quotes, dashes, ellipsis.
2. **`[[rule]]`** replaces plain spaces with no-break spaces. All rules match against the
   *original* text, in file order. When two rules mark the same space, the later rule decides
   which character it gets. The text never changes length.
3. **`[[nobreak]]`** marks spans that must not break; they get the *No Break* character style.
   This runs after the rules, so patterns must also accept U+00A0 and U+202F where spaces were.
4. **`[url]`** marks web addresses. Addresses up to `short` characters are no-break. Longer ones
   get the url style: no language, so no hyphenation, plus discretionary breaks after `/`.
5. **`[[check]]`** patterns are reported in the build report as "probably missed".

## Fields

| section | fields |
|---|---|
| `[meta]` | `name`, `indesign_language`, `standard` |
| `[vars]` | reusable regex pieces; write `{{NAME}}` in a pattern to use one |
| `[[normalize]]` | `id`, `description`, `pattern`, `replace` (`\\1` for groups), `examples = [[in, out]]` |
| `[[rule]]` | `id`, `description`, `pattern`, `group` (default 1; 0 = whole match), `char` (`"nbsp"` default, or `"fixed"`), `examples = [[in, out]]`, `counter = [texts this rule must not match]` |
| `[[nobreak]]` | `id`, `pattern`, `examples = [[in, span]]` |
| `[url]` | `pattern`, `short`, `trim`, `examples = [[in, span, "nb" or "url"]]` |
| `[[check]]` | `id`, `message`, `pattern`, `examples` (texts it must flag), `counter` (texts it must not flag) |

Write patterns as TOML literal strings (`'…'`), so backslashes need no escaping. The syntax is
Python `re`.

## Example notation

| in examples | character | InDesign |
|---|---|---|
| `~` | U+00A0 no-break space (flexes in justified text) | `~S` |
| `^` | U+202F fixed-width no-break space (thousands separator) | `~s` |

`examples` in a `[[rule]]` are checked against the output of the **whole pack**, so the expected
text includes what other rules do as well. That makes the examples a regression suite: a new
rule cannot quietly change the result of an old example.

## Adding rules the user gives you

- Use the user's examples exactly. Add a few of your own edge cases, then confirm them with the
  user.
- One idea per rule, with a clear `id` and a one-line `description`. The description is
  documentation for the next person.
- Add `counter` examples for the false positives you can think of. In Czech, for example,
  "5 mladých" must not be treated as the unit "m".
- Run `test_languages.py`. All examples must pass before you build.
- Try real text with `python3 scripts/typography.py <code> "…"`.

## New language

1. `cp -r languages/_template languages/<code>`
2. Set `[meta]`. The `indesign_language` value must be an InDesign language id, for example:
   - `$ID/Czech`, `$ID/Slovak`, `$ID/Polish`, `$ID/French`,
   - `$ID/English: USA`, `$ID/English: UK`, `$ID/German: 2006 Reform`,
   - `$ID/[No Language]`.
3. Put the user's rules in, run the tests, then build a sample.
4. If the language is not in `languages/languages.toml`, add a row there too (quotes, words,
   dash, group, abbr, and an InDesign name checked against a real export).
5. Add the code to the table in the repository README.
