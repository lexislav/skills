# Claude skills

Agent skills for design and publishing work, built on real jobs. They follow the open
[Agent Skills](https://agentskills.io) format (a folder with a `SKILL.md`), so they work in any
agent that reads skills: Claude Code, OpenAI Codex, GitHub Copilot, Cursor, Gemini CLI and
others. They are developed and tested mainly in [Claude Code](https://claude.com/claude-code),
where the repository is also a plugin marketplace: one command installs it, and updates come
with `git push`.

> **Status:** early. The skills are used on real jobs and improved after each one. What was
> learned is written down in each skill's `references/lessons.md`.

## What is a skill?

A skill is a folder of instructions, scripts and reference notes. The agent reads it when a task
matches the skill's description. The skill doesn't change what the agent can do in principle, but
it makes the agent do a recurring job *your* way, every time:

- the same steps,
- the same checks,
- the same tools,
- the lessons from earlier jobs.

## Skills in this repository

| Plugin | Use it when you want to… |
|---|---|
| [**idml-publisher**](plugins/idml-publisher/README.md) | turn a PDF, Word document, Markdown or plain text into an InDesign/Affinity file (IDML). You get clean paragraphs, real paragraph and character styles, correct typography for the language (17 languages, with detailed rules for Czech) and balanced headings. |
| [**epub-publisher**](plugins/epub-publisher/README.md) | turn the same sources, or the reviewed text of an IDML job, into an EPUB 3 e-book. You get one chapter per story, a table of contents from the headings, CSS generated from the same styles, and the same language typography as in print. |
| [**pdf-publisher**](plugins/pdf-publisher/README.md) | typeset the same text into a finished PDF without a layout program: a print PDF with bleed, crop marks and CMYK, or a screen PDF with links, bookmarks and accessibility tags. Uses [Typst](https://typst.app), which must be installed. |

## Install

### Claude Code (recommended)

```
/plugin marketplace add lexislav/skills
/plugin install idml-publisher@lexislav
/plugin install epub-publisher@lexislav
/plugin install pdf-publisher@lexislav
```

Restart Claude Code if it asks you to. Then ask in plain words, for example:

> Make an IDML from `report.docx` in the format of last year's report, Czech typography.

Claude picks the skill by itself. You don't need to name it.

**Update** to the latest version:

```
/plugin marketplace update lexislav
```

### Other agents

Clone the repository once, then link the skill folder into your agent's skills folder:

```bash
git clone https://github.com/lexislav/skills.git ~/skills
ln -s ~/skills/plugins/idml-publisher/skills/idml-publisher ~/.codex/skills/idml-publisher
ln -s ~/skills/plugins/epub-publisher/skills/epub-publisher ~/.codex/skills/epub-publisher
ln -s ~/skills/plugins/pdf-publisher/skills/pdf-publisher ~/.codex/skills/pdf-publisher
```

`git pull` in `~/skills` then updates every agent that links to it.

Each agent looks for skills in its own folder, and the paths change between versions, so check
your agent's documentation:

| Agent | User-level folder | Project-level folder |
|---|---|---|
| Claude Code (without the plugin) | `~/.claude/skills/` | `.claude/skills/` |
| OpenAI Codex | `~/.codex/skills/` | `.agents/skills/` |
| GitHub Copilot (VS Code) | `~/.copilot/skills/` | `.github/skills/` |
| Cursor | `~/.cursor/skills/` | `.cursor/skills/` |
| Gemini CLI | `~/.gemini/skills/` | `.gemini/skills/` |

Agents with no skills support can still use the scripts. Point the agent at `SKILL.md` and
ask it to follow that file, or run the command yourself (see the skill's README).

### What works where

The instructions and scripts run in any agent that can run a shell command, with plain
Python 3.9+ (the version built into macOS is enough). Everything that decides the output (typography, styles, the IDML itself) is
done by the scripts, not by the model, so the result does not depend on the agent.
Optional extras depend on the environment:

| | Claude Code | other agents |
|---|---|---|
| Building the IDML or EPUB, typography, tests | ✔ | ✔ |
| Install and update as a plugin | ✔ | by hand (`git pull`) |
| Visual check of the result in Affinity | ✔ with the Affinity connector | only with a similar connector; otherwise the user checks |
| EPUB validation with epubcheck | ✔ when it is installed | ✔ when it is installed |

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
  epub-publisher/                      the same layout
shared/text-core/                      code and data shared by the publisher skills (the original)
tools/sync_shared.py                   copies shared/text-core/ into the skills; --check in CI
.github/workflows/test.yml             runs every skill's tests on each push
```

## Adding a skill

1. Create `plugins/<name>/`:
   - `.claude-plugin/plugin.json` (name, version, description),
   - `README.md`,
   - `skills/<name>/SKILL.md`.
2. Write a *specific* `description` in the SKILL.md front matter. The agent decides from it alone
   whether to load the skill: say what the skill does and the phrases a user would use.
3. Add the plugin to `.claude-plugin/marketplace.json`.
4. Add tests if the skill has scripts, plus a step in `.github/workflows/test.yml`.
5. Check the manifests: `claude plugin validate .` and `claude plugin validate plugins/<name>`.

Keep skills agent-neutral:

- **Format:** only `name` and `description` in the front matter. The description must be
  1024 characters or fewer.
- **Logic in scripts with tests,** not in the instructions.
- **No tool names in `SKILL.md`.** Describe what to do ("if you can render the page…"), and
  make tool-specific steps optional.

### Shared code

The publisher skills share their text core (typography, language rules, the tagged-text
reader, the extractor, presets, examples). It lives once in `shared/text-core/` and is
**copied** into each skill, because a skill folder must work on its own when it is copied
into an agent's skills folder. Edit the files in `shared/text-core/`, then run
`python3 tools/sync_shared.py`; CI fails when a copy differs. Details:
[shared/README.md](shared/README.md).

### Improving a skill

- After a job, write what you learned in the skill's `references/lessons.md`.
- When a lesson keeps coming back, turn it into a rule in `SKILL.md` or into code with a test.
- Bump `version` in `plugin.json` when the change matters to people who installed it.

## License

[MIT](LICENSE) – use, change and share freely.
