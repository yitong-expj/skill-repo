<!--
文档版本：1.9
最后更新：2026-12-16
说明：公开版变更记录草稿。只写公开版本；私有开发史不对外。
-->

# Changelog

## 36.9 - 2026-12-16

Five more agents can run the rules part of the checkup. Claude Code and Codex work the same as 36.8.

- New agents: AGY (Antigravity), Cursor, Grok Build, Kimi Code and Qoder. They check rule files, skills and MCP; they do not measure 30-day usage or write the report. AGY and Cursor can measure how much a new session reads first.
- One table (`references/agents.md`) now lists, for each agent, which rule files it reads, where its skills and MCP config live, and its one-shot command.
- Cursor: rule files in `.cursor/rules/` must end in `.mdc`; a `.md` file there is not read, and the checkup now says so.
- The script commands no longer show `--agent claude` as the only choice.
- Tested once each in Claude Code, Codex, AGY and Cursor. Grok Build, Kimi Code and Qoder are not tested yet.

---

多支持 5 个 Agent 的规则体检，Claude Code、Codex 的用法和 36.8 相同：新增 AGY、Cursor、Grok Build、Kimi Code、Qoder，只查规则文件、技能和 MCP，不量 30 天用量、不出报告（AGY、Cursor 能量出每次开会话先读多少）；各 Agent 读哪些规则文件、技能和 MCP 配置在哪、单次命令怎么写，集中在一张表（`references/agents.md`）；Cursor 的 `.cursor/rules/` 里只认 `.mdc`，写成 `.md` 的读不到，体检会指出来；脚本命令不再只写 `--agent claude`。Claude Code、Codex、AGY、Cursor 各实测一次；Grok Build、Kimi Code、Qoder 还没实测。

## 36.8 - 2026-12-16

Report layout fixes. The checkup itself works the same as 36.7.

- Recheck cards: the "N% lower than before" stamp now sits under the "Now" bar. Before, it could cover the bar above it, or the number in the "Now" bar (English text, narrow cards).
- Recheck cards: the "Before" bar shows only the number; the details move to a tooltip. Before, long text ran past the bar and was hard to read in light mode.
- The project path no longer makes the English report scroll sideways at 601–690 px.
- README: added the skills.sh install badge.

---

报告排版修正，体检本身和 36.7 相同：复查卡片的“比改前少 N%”章挪到“现在”那条下面，不再压住上一行或“现在”条里的数字；“改前”那条只放数字，说明放到悬停提示里，免得长字跑出灰条、浅色模式下看不清；英文报告在 601–690 像素宽时项目路径不再撑出横向滚动；README 加 skills.sh 安装数徽章。

## 36.7 - 2026-12-16

New Chinese name: 上下文体检 (context checkup). The English name stays context-rx. The skill works the same as 36.6.

- The Chinese README title, the skill title and the Chinese report footer use the new name.

---

中文名改为“上下文体检”，英文名仍是 context-rx，Skill 行为和 36.6 相同：中文介绍页标题、Skill 标题、中文报告页脚换成新名字。

## 36.6 - 2026-12-16

README only. The skill works the same as 36.5.

- The top of the README now shows a report screenshot and a one-line install.
- Added "See it work" (a real reply) and "Check the install".
- The problem section now uses a measured example.
- Fixed the date of 36.5 below.

---

只改说明文档，Skill 行为和 36.5 相同：README 开头加报告截图和一行安装命令；加“看它怎么工作”（真实回复）和“验证安装”；问题一节改用实测例子；补上 36.5 的发布日期。

## 36.5 - 2026-12-16

First public release. Version numbers continue from private development.

- Four tasks: set up, checkup, recheck, usage data only.
- Works with Claude Code and Codex. Antigravity (AGY) checks rules only and gives no numbers.
- Every run writes an offline HTML report with a score (0–100, five tiers), current values, baselines, a to-do list and expected savings.
- Changes only what you agree to. Backs up first, gives undo commands, then measures the result in a new session.
- Replies and reports in English or Chinese.
- Scripts need Python 3.8 or later, use only the standard library, and do not use the network.

---

首次公开发布，版本号沿用私有开发时的编号。四种用法：初始化、定期体检、复查、只看数据；支持 Claude Code、Codex（AGY 只查规则、不出数字）；每次出离线 HTML 报告，含体检分（0–100，五档）；只改你同意的项，改前备份、给撤销命令、新会话实测；回复和报告支持中文、英文；脚本要 Python 3.8 或更高版本，只用标准库，不联网。
