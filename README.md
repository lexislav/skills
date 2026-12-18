# Claude skills

Skills for [Claude Code](https://claude.com/claude-code), packaged as a plugin marketplace.

## Install

In Claude Code:

```
/plugin marketplace add lexislav/claude-skills
/plugin install idml-publisher@lexislav
```

Or copy a skill folder (`plugins/<plugin>/skills/<skill>/`) into `~/.claude/skills/`.

## Skills

| Plugin | What it does |
|---|---|
| [idml-publisher](plugins/idml-publisher/skills/idml-publisher/SKILL.md) | Turns source documents (PDF, DOCX, Markdown, text) into InDesign/Affinity IDML: clean paragraphs, paragraph and character styles, language typography with hidden characters, balanced headings, master pages and threaded frames. |

### idml-publisher – languages

Common rules (quotes, dashes, one-letter words, number + unit, digit groups, French spacing) for
cs, sk, pl, de, fr, en, en-gb, es, it, pt, nl, hu, ru, uk, sv, fi, da. Detailed extra rules for
**Czech** (titles, legal forms, dates, phones, IČO, postcodes, URLs). The rules are TOML files
with examples that run as tests. Add or correct rules in
`plugins/idml-publisher/skills/idml-publisher/languages/`.

Presets: `a4-report` (Georgia + Helvetica Neue) and `annual-report-215-square`.

## Layout

```
.claude-plugin/marketplace.json     the marketplace: lists the plugins
plugins/<plugin>/
  .claude-plugin/plugin.json        plugin manifest
  skills/<skill>/SKILL.md           the skill (+ scripts, references, tests)
```

Adding a skill: create `plugins/<name>/` with `.claude-plugin/plugin.json` and
`skills/<name>/SKILL.md`, then add the plugin to `.claude-plugin/marketplace.json`.

## Tests

```
cd plugins/idml-publisher/skills/idml-publisher && python3 -m unittest discover -s tests
```

Python 3.11+ is needed, with no other dependencies. PDF extraction also needs `pymupdf`.

## License

MIT
