<!--
Version: 1.6
Updated: 2026-12-16
Note: English README draft for the public release. Goes into the package root on export; not part of the private install package.
1.6: version number changed to 36.9; added the 5 rules-only agents (badge, requirements, install, usage).
1.5: version number changed to 36.8; added the skills.sh install badge.
1.4: version number changed to 36.7.
1.3: 4 badges under the title (version, license, Python, supported agents).
1.2: report screenshot and one-line install at the top; added "See it work" and "Check the install"; the problem section now uses a measured example.
-->

# context-rx

> **Moved**: context-rx now lives in its own repository, [yitong-expj/context-rx](https://github.com/yitong-expj/context-rx). This copy stays at 36.9 and gets no more updates. New install command: `npx skills add yitong-expj/context-rx -g -a claude-code -a codex` (it replaces a copy installed from here).

[![version](https://img.shields.io/badge/version-36.9-blue)](CHANGELOG.md) [![license: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE) [![python 3.8+](https://img.shields.io/badge/python-3.8%2B-3776AB?logo=python&logoColor=white)](#requirements) [![works with Claude Code | Codex](https://img.shields.io/badge/works%20with-Claude%20Code%20%7C%20Codex-D97757)](#install) [![rules check: AGY | Cursor | Grok | Kimi | Qoder](https://img.shields.io/badge/rules%20check-AGY%20%7C%20Cursor%20%7C%20Grok%20%7C%20Kimi%20%7C%20Qoder-8A8A8A)](#requirements) [![skills.sh](https://skills.sh/b/yitong-expj/skill-repo)](https://skills.sh/yitong-expj/skill-repo/context-rx)

[中文](README.md)

A checkup for the context of Claude Code and Codex: it finds what the AI re-reads for nothing in every session, and cuts it.

![Top of a checkup report: score 52, Wasteful; points lost to too much at session start (−14) and sessions too long (−34)](assets/report-en.webp)

<sub>A checkup report from one of the author's real projects. The project name and path are replaced.</sub>

```bash
npx skills add yitong-expj/skill-repo --skill context-rx -g -a claude-code -a codex
```

[Install](#install) · [See it work](#see-it-work) · [Measured results](#measured-results) · [Data and privacy](#data-and-privacy)

Rx is the sign for a prescription. It works like a doctor: first a checkup, then a prescription. It changes nothing until you agree, and it backs up every file before it changes it.

## The problem

Each time you start a session, the AI reads a large fixed load before you type anything: the system prompt, tool descriptions, rule files (AGENTS.md, CLAUDE.md), memory (MEMORY.md), and the lists of skills and MCP servers. Then it reads that load again with every message you send.

Every part of that load you never use costs tokens on every message. And the more cluttered the rules are, the easier it is for the AI to miss the few rules that matter.

An example: in one of the author's projects, every message first loaded 49,208 tokens. The checkup found about 17,000 of them were wasted: 4 built-in tools not used in 30 days, 10 skills used only in other projects, and a memory index that was too long. After the changes, the load dropped to 32,257 tokens (⬇️ 34%), and every message since reads that much less.

## What it does

| Task | When | What to say |
|---|---|---|
| Set up | A new project has no AGENTS.md, or you just installed an agent | "set up" |
| Checkup | The project has been in use for a while; run it every few weeks | "checkup" |
| Recheck | 7 days after you apply a checkup | "token checkup recheck" |
| Usage data only | You want the numbers, not a plan | "usage data only, from 11-20 to 12-06" |

A checkup looks for:

- built-in tools, MCP servers and skills not used once in 30 days;
- duplicate rules, and rules at the wrong level (a rule for one subfolder written in the root file);
- a MEMORY.md over its limit, so the AI never reads the end of it;
- whether tool search is on, how many requests hit the cache, and whether sessions run too long.

Every run writes an offline HTML report. At the top is a **score** (0–100): out of every 100 tokens, how many stay within the baseline. There are five tiers: 95 and up is Lean, 80 and up Fair, 65 and up Heavy, 50 and up Wasteful, below 50 Very wasteful. Below the score, each item shows the current value, the baseline and the gap, then the to-do list and the expected savings.

## See it work

In Claude Code, type:

```text
/context-rx give this project a checkup and cut what you can
```

It reads 30 days of logs, writes the offline report (the image at the top), then replies with the result and the to-do list. This is the real reply for the project at the top, with 5 of its 14 to-dos:

> **📌 Existing project · score 52 🟠 Wasteful · 2 severe problems · 1 moderate problem · 14 to-dos · session start 46,848 → 36,898 tokens (🟢 ⬇️ 21%)**
>
> | # | What | Saves | Type |
> |---|---|---|---|
> | 1 | Global: turn off the blender and Mureka MCP servers | 1,500 per session | Agent does it (your call) |
> | 4 | Slim down MEMORY.md | 6,100 per session | Agent does it |
> | 5 | Turn off ReportFindings and ListAgents | 1,250 per session | Agent does it |
> | 6 | Turn off 5 skills in this project, including gen-video and dataviz | 1,100 per session | Agent does it |
> | 12 | Use one session per task; run /clear before switching tasks | — | You do it |
>
> 1. Reply **apply** plus numbers, for example "apply 1": I change only those items. I back up first and give you a new report to compare afterwards.
> 2. Reply **apply all**: I change 1, 4, 5, 6, 11, 13, 2, 3, 7, 8, 9, 10.

The ⬇️ 21% in the reply counts only what file changes save. The "44% less" in the report also counts to-do 12, which saves by changing how you work.

At this point it has changed no files. Next:

1. You reply "apply 1 4" (only these items), "apply all", or "details 4" (show exactly which lines item 4 changes).
2. It backs up, makes the changes, and gives you the undo commands.
3. You start a new session, say anything, then come back and say "done". It measures the new numbers and writes an after-report.
4. After 7 days, say "token checkup recheck" to see whether the savings held.

## Measured results

| Project | What changed | Loaded at session start |
|---|---|---|
| Real project A | Turned off 5 unused tools and 2 MCP servers; slimmed MEMORY.md | 51,597 → 31,301 tokens (⬇️ 39%) |
| Real project B | Turned off 4 tools; turned off 10 skills used only in other projects; shortened the MEMORY.md index | 49,208 → 32,257 tokens (⬇️ 34%) |

These numbers come from the logs of new sessions before and after the change. They are not estimates. They come from two of the author's own projects only. What you save depends on how much unused load your project carries now.

Please note:

- **Some of the load cannot be cut.** Claude Code with no setup at all still loads about 18,000 tokens per session. context-rx can only cut what you added.
- **The checkup itself costs tokens.** If your project already loads little, it may not pay off.
- **The AI can do this without it.** The author ran a comparison: telling the AI "help me save tokens" gave about the same result, and context-rx used more tokens. Its value is a consistent method (for example, it always checks tool search, and it trusts the logs, not guesses), a report, undo, and a recheck.
- **Most lost points come from long sessions.** The author's 5 projects scored 51–68, and about 70% of the lost points came from long sessions. Editing files cannot fix that; changing habits can: use one session per task.

## Requirements

- Claude Code or Codex: measures tokens and writes the report.
- AGY (Antigravity), Cursor, Grok Build, Kimi Code and Qoder also work, but only check rule files, skills and MCP. They give no 30-day usage and no report. AGY and Cursor can measure how much a new session reads first. The author has not tested Grok Build, Kimi Code or Qoder yet.
- Python 3.8 or later. Both scripts use only the standard library; nothing else to install. Tested on 3.8, 3.9 and 3.14.
- OS: tested on macOS only. Linux and Windows are not tested. `--open` (open the report automatically) works on macOS only; on other systems, open the report file yourself.

Without Python, it does not calculate numbers by hand. It tells you how to install Python, then asks whether to check the rule files only.

## Install

Install it for Claude Code and Codex with the [skills](https://github.com/vercel-labs/skills) CLI (needs Node.js 22.20 or later):

```bash
npx skills add yitong-expj/skill-repo --skill context-rx -g -a claude-code -a codex
```

Without Node, copy the whole `context-rx` folder into a skills folder:

| Agent | For all projects | For one project |
|---|---|---|
| Claude Code | `~/.claude/skills/context-rx/` | `<project>/.claude/skills/context-rx/` |
| Codex | `~/.agents/skills/context-rx/` | `<project>/.agents/skills/context-rx/` |

For example:

```bash
git clone https://github.com/yitong-expj/skill-repo.git
mkdir -p ~/.claude/skills
cp -R skill-repo/skills/context-rx ~/.claude/skills/context-rx
```

AGY, Cursor, Grok Build and Kimi Code also read the Codex copy (`~/.agents/skills/`). Qoder needs its own copy: add `-a qoder` to the command, or put it in `~/.qoder/skills/context-rx/` by hand.

Then start a new session.

### Check the install

1. Run this command in a terminal. It prints one version line for each agent you installed it for, for example `version: "36.9"`:

   ```bash
   grep -H 'version:' ~/.claude/skills/context-rx/SKILL.md ~/.agents/skills/context-rx/SKILL.md
   ```

2. In Claude Code, start a new session and type `/`. If `context-rx` is in the list, Claude Code has found it.

## Usage

You must call it by name. The AI does not start it by itself.

- Claude Code: `/context-rx give this project a checkup and cut what you can`
- Codex: `$context-rx this project has no AGENTS.md yet, set one up`
- Cursor: `/context-rx check my rules`

For what happens after the checkup (apply, undo, recheck), see [See it work](#see-it-work).

## Language

Replies and reports come in English or Chinese. It picks the language in this order:

1. the reply language set in your own instructions (said in the chat, written in your global or project rules, or the Claude Code `language` setting);
2. the language of your message;
3. if you type only `/context-rx` and nothing else, your system language.

If you write in another language, it replies in that language and writes the report in English. If the language is wrong, just say "in English".

## What it changes, and what it does not

It changes only the items you agree to. It may change: the project's AGENTS.md and CLAUDE.md, Claude Code's MEMORY.md, and the settings files of Claude Code and Codex (to turn off tools, MCP servers or skills, or to turn on tool search).

It does not:

- delete any file;
- make Git commits or pushes;
- decide for you anything that affects other projects (for example, turning off a skill everywhere). Such items are always marked "your call".

## How it differs from context-xray

[context-xray](https://github.com/BuilderIO/agent-native) also shows where an AI's context goes, and also gives a 0–100 score. The author has read its source code but has not run it. The main differences:

| | context-rx | context-xray |
|---|---|---|
| Looks at | The fixed load at session start, plus session usage | Where context goes inside sessions |
| Gives you | Which file and which lines to change; it makes the change after you agree | Tips on prompts and habits |
| Changes files | Yes: backs up first, gives undo commands, rechecks after 7 days | Does not change your rules or settings |
| Runs on | Python 3.8+ | Node.js |

To see where a session spends most, either tool works. To actually cut the extra fixed load, use context-rx.

## Data and privacy

- Both scripts read only local session logs and settings. They do not use the network.
- Reports go to `~/.local/state/context-rx/reports/`, and backups to `~/.local/state/context-rx/backups/`.
- Settings files often hold secrets. It reads and changes only the one key it needs, with a script. It never reads a whole settings file aloud and never prints a secret in a reply. It never moves an MCP setup that holds a secret into a file that gets committed.

## Undo and uninstall

- To undo a change: run the undo commands it gave you, which copy the backups back. Do not copy back the whole `~/.claude.json`; restore only the key that changed.
- To uninstall: delete `context-rx` from the skills folder. Reports and backups are in `~/.local/state/context-rx/`; deleting them is up to you.

## Known limits

- It reads the internal session log formats of Claude Code and Codex. When those tools update, the format may change and the numbers may become wrong.
- The skill's instructions are written in Chinese. Replies and reports support English and Chinese. A native English speaker has not yet reviewed the English text; corrections are welcome.
- The model sometimes picks the wrong language. Say "in English" to fix it.
- Project setup, and checkups run in Codex, have not been evaluated systematically yet.

## License

MIT. See [LICENSE](LICENSE).
