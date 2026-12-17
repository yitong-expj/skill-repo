<!--
版本：1.1
更新时间：2026-12-16
1.1：新建。七个 Agent 的规则文件、技能目录、MCP 配置、单次命令和能量什么，集中在这一处；其他文件只写“按 agents.md”。
来源：2026-12-16 调研（官方文档为主），标“未证实”“未实测”的不当事实用。
-->

# 七个 Agent 在哪里读规则、技能和 MCP

何时读：SKILL.md“选择情况”定下当前 Agent 之后。只看当前 Agent 那一行；别的 Agent 那几行，只在合并守则（agent-init.md）和 SKILL.md 共用约束第 8 条核对时看。

## 1. 认出当前 Agent，能量什么

| Agent | 系统提示里的产品名 | 命令 | 量 token | 脚本 `--agent` |
|---|---|---|---|---|
| Claude Code | Claude Code | `claude` | 能，读日志 | `claude` |
| Codex | Codex | `codex` | 能，读日志 | `codex` |
| AGY | Antigravity | `agy` | 只量常驻开销（第 4 节） | 不跑脚本 |
| Cursor | Cursor | `cursor-agent` | 只量常驻开销（第 4 节） | 不跑脚本 |
| Grok Build | Grok Build | `grok` | 量不了 | 不跑脚本 |
| Kimi Code | Kimi Code | `kimi` | 量不了 | 不跑脚本 |
| Qoder | Qoder | `qodercli`（新版也叫 `qoder`） | 量不了 | 不跑脚本 |

- “不跑脚本”的 Agent 只查规则：不跑 `usage_report.py`、`render_report.py`，不出 HTML 报告；结论写“量不了，只查了规则”，量了常驻开销的再写那个数。不改用别的 Agent 的日志来量。
- Cursor 已并入 Grok Build（官方文档把 `cursor-agent` 叫旧版命令行），但两者的配置目录分开：Cursor 用 `~/.cursor/`，Grok Build 用 `~/.grok/`。按系统提示里的产品名认，认不出就问用户。
- Grok Build、Kimi Code 本 Skill 没实测过，下面它们的位置都照官方文档写；方案里涉及它们的项标“未实测”。

## 2. 规则文件

| Agent | 全局守则文件（本 Skill 只写这一个） | 也会读、只读不改 | 项目里读哪些 | 读 CLAUDE.md |
|---|---|---|---|---|
| Claude Code | `~/.claude/CLAUDE.md` | `~/.claude/rules/*.md` | 当前目录和各级上级目录有非空 CLAUDE 系文件时只读它们，一个都没有才读 AGENTS.md（optimize.md 第 2 节第 5 项） | 读 |
| Codex | `~/.codex/AGENTS.md` | — | Git 仓库根到当前目录每层 AGENTS.md，合计默认只读前 32 KiB | 不读 |
| AGY | `~/.gemini/AGENTS.md` | `~/.gemini/config/AGENTS.md`、`~/.gemini/config/GEMINI.md`、`~/.gemini/config/rules/*.md`；`~/.gemini/GEMINI.md`（Gemini CLI 也读它） | 当前目录到仓库根每层 AGENTS.md 或 GEMINI.md、`.agents/rules/*.md` | 不读 |
| Cursor | 没有文件：用户规则在设置里（Customize → Rules），由你来做 | — | 项目根和各子目录的 AGENTS.md、`.cursor/rules/*.mdc`（只认 `.mdc`）；命令行还读项目根的 CLAUDE.md | 命令行读项目根的 |
| Grok Build | `~/.grok/AGENTS.md`（文档只写“全局规则在 `~/.grok/`”，文件名未证实） | — | 仓库根到当前目录每层 AGENTS.md、CLAUDE.md、CLAUDE.local.md，`.grok/rules/*.md`；也读 `.claude/rules/`、`.cursor/rules/` 下的 `.md`（不读 `.mdc`）；规则文件不论写了什么条件，一律每次都读 | 读 |
| Kimi Code | `~/.kimi-code/AGENTS.md` | `~/.agents/AGENTS.md` | 仓库根到当前目录每层 AGENTS.md 和 `.kimi-code/AGENTS.md` | 不读 |
| Qoder | `~/.qoder/AGENTS.md` | — | 当前目录向上到仓库根的 AGENTS.md、AGENTS.local.md、`.qoder/rules/**/*.md`（标了“总是”的每次都读，其余按条件读） | 不读 |

- 接上共用文件 `~/.config/agents/AGENTS.md`（agent-init.md）：AGY 用一行引入；Cursor 没有全局文件，出一项“你来做”，步骤写“把共用文件正文贴进 Cursor 设置的用户规则”；其余五个都用标记段。
- 子目录的规则：Codex、AGY 从根目录启动时不读子目录的 AGENTS.md；Cursor 的子目录 AGENTS.md 只管那个子目录；Qoder 读到子目录里的文件时才补读那里的 AGENTS.md；Grok Build、Kimi Code 启动时只读到当前目录为止。所以挪进子目录的规则，根目录都要留指路（optimize.md 第 2 节第 9 项）。
- 同一项目里 AGENTS.md 和 CLAUDE.md 都有正文时，“读 CLAUDE.md”一列写“读”的 Agent 两份都读，内容重复就多花 token。

## 3. 技能和 MCP

| Agent | 用户级技能目录 | 项目技能目录 | 全局 MCP 配置 | 项目 MCP 配置 |
|---|---|---|---|---|
| Claude Code | `~/.claude/skills/` | `.claude/skills/` | `~/.claude.json` 的 `mcpServers` | `.mcp.json`、`~/.claude.json` 的 `projects["<路径>"]` |
| Codex | `~/.agents/skills/` | `.agents/skills/` | `~/.codex/config.toml` | `.codex/config.toml` |
| AGY | `~/.gemini/antigravity-cli/skills/`、`~/.gemini/skills/`、`~/.agents/skills/` | `.agents/skills/` | `~/.gemini/config/mcp_config.json` | `.agents/mcp_config.json` |
| Cursor | `~/.cursor/skills/`、`~/.agents/skills/` | `.cursor/skills/`、`.agents/skills/` | `~/.cursor/mcp.json` | `.cursor/mcp.json` |
| Grok Build | `~/.grok/skills/`、`~/.agents/skills/`，默认也读 Claude Code 的技能和 MCP | `.grok/skills/` | `~/.grok/config.toml` | `.grok/config.toml`；也读 `.mcp.json`、`.cursor/mcp.json` |
| Kimi Code | `~/.kimi-code/skills/`、`~/.agents/skills/` | `.kimi-code/skills/`、`.agents/skills/` | `~/.kimi-code/mcp.json` | `.mcp.json`、`.kimi-code/mcp.json` |
| Qoder | `~/.qoder/skills/` | `.qoder/skills/` | `~/.qoder/settings.json` 的 `mcpServers` | `.qoder/settings.json`、`.qoder/settings.local.json`、`.mcp.json` |

- 这一节的 MCP 配置文件，和 `~/.claude/settings.json`、项目 `.claude/settings*.json`、`~/.gemini/settings.json`，都常有令牌和密钥：照 SKILL.md 共用约束第 7 条，只取要看的那个键。
- `~/.agents/skills/` 是共用的：Codex、AGY、Cursor、Grok Build、Kimi Code 都读。挪走或改它里面的技能，风险格写清这几个都受影响。
- AGY、Cursor、Grok Build、Kimi Code、Qoder 的技能和 MCP 用没用过量不了：在“查了什么”写一行“➖ 用量量不了”，写装了几个、约多少 token，不出停用、挪走的项。AGY 的例外见 optimize.md 第 2 节第 3 项。

## 4. 单次命令：核对规则、量常驻开销

在项目目录跑。“复述规则”指让它不用工具，原样说出某条规则；说不出就是没读到。

| Agent | 单次命令 | 常驻开销取哪几个数 | 留不留会话 |
|---|---|---|---|
| Claude Code | `claude -p --no-session-persistence "<问题>"` | 用脚本的 `base`，不用这条 | 不留 |
| Codex | `codex exec --ephemeral "<问题>"` | 用脚本的 `base`，不用这条 | 不留 |
| AGY | `agy -p "<问题>" --output-format json` | `usage.input_tokens + usage.cache_read_tokens` | 留 |
| Cursor | `cursor-agent -p "<问题>" --output-format json --trust` | `usage.inputTokens` 和 `usage.cacheReadTokens` 两个都写，不相加（是否重叠未证实）；改前改后各比各的 | 留 |
| Grok Build | `grok -p "<问题>" --output-format json`（未实测） | 不量 | 留 |
| Kimi Code | `kimi -p "<问题>"`（未实测） | 不量 | 留 |
| Qoder | `qodercli -p "<问题>" --output-format json`（未实测） | 不量 | 留 |

- 量常驻开销用 `"回复 ok"`；改前、改后各跑一次。每跑一次都是一次真实请求。
- “留”的会话会混进这个 Agent 以后的记录：方案里写明跑了几次。
