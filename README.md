# Claude skills

Skills for [Claude Code](https://claude.com/claude-code), built from real design and publishing
work. Each skill is a plugin, and the repository itself is a plugin marketplace, so a single
command installs it and updates come with `git push`.

> **Status:** early. The skills are used on real jobs and improved after each one. What was
> learned is written down in each skill's `references/lessons.md`.

## What is a skill?

A skill is a folder of instructions, scripts and reference notes. Claude reads it when a task
matches the skill's description. The skill doesn't change what Claude can do in principle, but
it makes Claude do a recurring job *your* way, every time:

- the same steps,
- the same checks,
- the same tools,
- the lessons from earlier jobs.

## Skills in this repository

| Plugin | Use it when you want to… |
|---|---|
| [**idml-publisher**](plugins/idml-publisher/README.md) | turn a PDF, Word document, Markdown or plain text into an InDesign/Affinity file (IDML). You get clean paragraphs, real paragraph and character styles, correct typography for the language (17 languages, with detailed rules for Czech) and balanced headings. |

More will follow (planned: EPUB and print-PDF publishers that share the text-preparation core).

## Install

In Claude Code:

```
/plugin marketplace add lexislav/claude-skills
/plugin install idml-publisher@lexislav
```

Restart Claude Code if it asks you to. Then ask in plain words, for example:

> Make an IDML from `report.docx` in the format of last year's report, Czech typography.

Claude picks the skill by itself. You don't need to name it.

**Update** to the latest version:

```
/plugin marketplace update lexislav
```

**Without the plugin system**, copy a skill folder by hand:

```
cp -r plugins/idml-publisher/skills/idml-publisher ~/.claude/skills/
```

## Repository layout

```
.claude-plugin/marketplace.json        the marketplace – lists every plugin
plugins/
  idml-publisher/
    .claude-plugin/plugin.json         plugin name, version, description
    README.md                          for people: what it does, how to use it
    skills/idml-publisher/
      SKILL.md                         for Claude: when to use it and the workflow
      scripts/  references/  languages/  presets/  examples/  tests/
.github/workflows/test.yml             runs every skill's tests on each push
```

## Adding a skill

1. Create `plugins/<name>/`:
   - `.claude-plugin/plugin.json` (name, version, description),
   - `README.md`,
   - `skills/<name>/SKILL.md`.
2. Write a *specific* `description` in the SKILL.md front matter. Claude decides from it alone
   whether to load the skill: say what the skill does and the phrases a user would use.
3. Add the plugin to `.claude-plugin/marketplace.json`.
4. Add tests if the skill has scripts, plus a step in `.github/workflows/test.yml`.
5. Check the manifests: `claude plugin validate .` and `claude plugin validate plugins/<name>`.

### Improving a skill

- After a job, write what you learned in the skill's `references/lessons.md`.
- When a lesson keeps coming back, turn it into a rule in `SKILL.md` or into code with a test.
- Bump `version` in `plugin.json` when the change matters to people who installed it.

## License

[MIT](LICENSE) – use, change and share freely.
