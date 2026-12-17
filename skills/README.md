<!--
文档版本：7.1
最后更新：2026-12-17
-->

# Skills

## protein-intake-calculator

为明确确认健康、年满 18 岁且未处于孕期或哺乳期的成年人计算每日蛋白质目标，并换算成三餐与常见食物份量。支持 kg／lb 体重与 cm／英寸／ft + in 身高；年龄没有回答或不能确认时停止计算。

- [使用说明](protein-intake-calculator/README.md)
- [Skill 文件](protein-intake-calculator/SKILL.md)
- [版本记录](protein-intake-calculator/CHANGELOG.md)
- [MIT 许可证](protein-intake-calculator/LICENSE)

## context-rx

**已搬到独立仓库 [yitong-expj/context-rx](https://github.com/yitong-expj/context-rx)**。这里的 `context-rx/` 停在 36.9，不再更新。新安装命令：`npx skills add yitong-expj/context-rx -g -a claude-code -a codex`。

**Moved to [yitong-expj/context-rx](https://github.com/yitong-expj/context-rx).** This folder stays at 36.9 and gets no more updates.

上下文体检：给 Claude Code、Codex 初始化新项目的 AGENTS.md，或给用了一段时间的项目做体检，找出每次开会话白花的 token（重复和放错级别的规则、没用的 MCP 和技能、缓存击穿、会话过长等）。每次出离线 HTML 报告和体检分；先给方案，经你同意才改，改前备份、可撤销。脚本要 Python 3.8 或更高版本。

A context checkup for Claude Code and Codex. It sets up AGENTS.md for a new project, or checks a project you have used for a while and finds the tokens that every session wastes (duplicate rules, rules at the wrong level, unused MCP servers and skills, cache misses, sessions that run too long). Every run writes an offline HTML report with a score. It shows a plan first and changes files only after you agree; it backs up first, and every change can be undone. The scripts need Python 3.8 or later.

- [新仓库 / New repository](https://github.com/yitong-expj/context-rx)
- [使用说明（36.9）](context-rx/README.md)
- [English README (36.9)](context-rx/README.en.md)
- [Skill 文件](context-rx/SKILL.md)
- [版本记录](context-rx/CHANGELOG.md)
- [MIT 许可证](context-rx/LICENSE)
