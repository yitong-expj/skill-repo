<!--
版本：3.3
更新时间：2026-12-16
3.3：Agent 的项也写 add（共用文件写 0）；初始化结论的合计由脚本按草稿原文算。
3.2：待做表样子改成脚本打印的四列（#、做什么、省多少、类型）。
3.1：不再装 context7、tavily；方案照 report.md 出 HTML 报告和三段终端回复。
-->

# Agent 初始化：先配好 Agent 的全局守则，再做项目

## 目录

1. 三个 Agent 在哪里读守则和 MCP
2. 判情况
3. 方案的样子
4. 改与验证
5. 常见错误

何时读：SKILL.md“选择情况”第 1 步。共用约束以 SKILL.md 为准。

当前 Agent：定义见 SKILL.md。一次只初始化一个 Agent。本机只装了一个 Agent（例如只有 AGY）也照常走：判情况只看这一个。不装 MCP（context7、tavily 这类由用户自己装）。

## 1. 三个 Agent 在哪里读守则和 MCP

| | Claude Code | Codex | AGY（Antigravity） |
|---|---|---|---|
| 全局守则文件（本 Skill 只写这一个） | `~/.claude/CLAUDE.md` | `~/.codex/AGENTS.md` | `~/.gemini/AGENTS.md` |
| 也会读、只读不改的 | — | — | `~/.gemini/config/AGENTS.md`、`~/.gemini/config/GEMINI.md`、`~/.gemini/config/rules/*.md`；`~/.gemini/GEMINI.md`（Gemini CLI 也读它，不改） |
| 接上共用文件的写法 | 标记段 | 标记段 | 一行引入（写法见表下），启动时展开原文 |
| 项目守则 | 有非空 CLAUDE 系文件时只读 CLAUDE 系 | 仓库根到当前目录每层 AGENTS.md，合计 32 KiB | 当前目录到仓库根每层 AGENTS.md 或 GEMINI.md；仓库根以上读不到；不读 CLAUDE.md |
| 全局 MCP | `~/.claude.json` 的 `mcpServers`（`claude mcp add --scope user --transport http <名> <地址>`） | `~/.codex/config.toml` 的 `[mcp_servers.<名>]`（远程用 `url`，密钥用 `http_headers` 或 `bearer_token_env_var`） | `~/.gemini/config/mcp_config.json` 的 `mcpServers`（远程用 `serverUrl` 加 `headers`，只支持 Streamable HTTP）；`agy mcp list` 查看 |

- 共用文件：`~/.config/agents/AGENTS.md`，三个 Agent 共用守则的唯一准绳。
- 标记段：`<!-- 共用文件 ~/.config/agents/AGENTS.md <版本> 开始 -->` 到 `<!-- 共用文件 结束 -->`，中间放共用文件去掉一级标题、版本行和更新时间行之后的正文（同 `optimize.md` 第 2 节第 5 项）。
- 引入行：`@[共用规则]` 后面紧接 `(~/.config/agents/AGENTS.md)`，中间不留空格，单独一行。AGY 的 `@[标签]` 加括号路径会展开原文；只写 `@文件名` 不展开。
- 接上共用文件：Claude Code、Codex 的全局守则文件里有标记段；AGY 的 `~/.gemini/AGENTS.md` 里有这行引入。
- 自写守则：全局守则文件里标记段或引入以外的非空内容；AGY 的 `~/.gemini/config/` 下的守则文件非空也算。`~/.gemini/GEMINI.md` 不算，不参与判情况，也不当合并来源。
- AGY 的守则每个文件上限 24,000 字节，全部常驻守则合计 20,000 token，超了大文件会改成指针。旧位置 `~/.gemini/antigravity/mcp_config.json` 新版 AGY CLI 不读。

## 2. 判情况（只按当前 Agent 的守则判，从上往下取第一条符合的）

| 情况 | 判据 | 守则怎么做 |
|---|---|---|
| C 已接上 | 共用文件存在，且当前 Agent 已接上它 | 标记段与共用文件正文不一致（版本或内容）时，出同步方案：以共用文件为准；标记段比共用文件多出的行，列进方案，由用户定挪进共用文件还是删掉。引入不用同步。都一致就报“守则不用改”，接着按 SKILL.md 第 2 步查要不要优化 |
| B 有现成内容 | 共用文件存在；或任何一个 Agent（含当前这个）有自写守则或标记段 | 共用文件存在时以它为准。不存在时，见下面“合并草稿”。然后给当前 Agent 写标记段或引入；已有标记段的，换成共用文件的正文 |
| A 全新 | 以上都不符合 | 用 [agent-template.md](agent-template.md) 注释以下的原文新建共用文件，再给当前 Agent 写标记段或引入 |

合并草稿（B 情况、共用文件不存在时）：

1. 把各 Agent 的自写守则和标记段内容合并去重，作为共用文件草稿。
2. 写法冲突的行逐条列进方案，由用户选一种。
3. 把 [agent-template.md](agent-template.md) 里有、草稿里没有的规则列为“建议补充”。模板规则与草稿某行写法冲突的，算冲突行，按第 2 步处理。
4. 草稿每一行都在方案里，由用户勾选；同意后整份一次写入共用文件，不分几次写。文件头照模板写一级标题、版本行（新建写 1.1）和更新时间行；不要写 1.0。

三种情况都不改已有的自写守则：当前 Agent 自写守则里与共用文件重复或冲突的行，逐条列进方案“查了什么”的 ⚠️ 行，由用户自己处理，或之后跑优化那段。不算改动。

专属的关键内容：当前 Agent 和别的不一样、且会影响行为的事实（例如 AGY 项目里不读 CLAUDE.md，项目要建 AGENTS.md），作为方案里的一项建议列出，用户同意才写；写在当前 Agent 的全局守则文件里、标记段或引入之后，不写进共用文件。文件里已经有这条意思的，不再建议。不写通用常识。

中途失败后再跑：照上表重新判。已写好的标记段或引入使它归 C，不会重复写。

## 3. 方案的样子

Agent 初始化的项和项目的项写进同一份待做清单，照 `report.md` 出 HTML 报告和终端回复（📌 结论、🛠️ 待做、👉 下一步）。项目还没有规则文件时用 `render_report.py --init`（见 `init.md`），否则照 `report.md` 体检。Agent 的项 `kind` 写 `other`，`save` 写 0，`add` 写这个全局文件每次开会话多读约多少 token（共用文件 `~/.config/agents/AGENTS.md` 写 0：各 Agent 读的是嵌进自己守则的那份），`what` 以“全局：”开头。用 `--init` 时，草稿全文放 `drafts`，结论里的合计由脚本按草稿原文算，不用自己加。下面是 Agent 初始化那几行在待做表里的样子：

````markdown
| # | 做什么 | 省多少 | 类型 |
|---|---|---|---|
| 1 | 全局：接上共用文件 | — | 自动执行 |
| 2 | 全局：加 AGY 专属提示 | — | 自动执行 |
````

自写守则里和共用文件冲突的行（例如 `~/.gemini/GEMINI.md` 里的一行），写进清单的 `checked`，`state` 用 ⚠️。Gemini CLI 也读 `GEMINI.md`，所以不改，由用户定。

## 4. 改与验证

1. 只改用户同意的项。先按 SKILL.md 共用约束第 2 条备份要改的文件，再改。
2. 改完验证：
   - 守则：在临时目录让当前 Agent 不用工具复述共用文件里的一句原文。AGY：`agy -p "不用任何工具，原样说出你的规则里含‘诚实’的那一行"`；Claude Code 用 `claude -p --no-session-persistence`，Codex 用 `codex exec --ephemeral`，不留会话记录。复述不出就是没接上。
   - 别的 Agent 的全局守则文件、共用文件（这次没写它时）哈希不变。
3. 回复照 `apply.md` 的样子写：改了哪几项、验证结果、备份位置和撤销命令。新建的文件（共用文件、`~/.gemini/AGENTS.md`）单独列出。
4. 再做用户同意的项目项（照 `init.md` 或 `optimize.md`）。

## 5. 常见错误

- 往 `~/.gemini/GEMINI.md` 写 AGY 的守则：Gemini CLI 也读它，两边会互相影响。
- 核对配置时整份打印：密钥会进会话。只输出“有值／无值”。
- 以为 AGY 和 Claude Code 一样读 CLAUDE.md：它只读 AGENTS.md 和 GEMINI.md。
