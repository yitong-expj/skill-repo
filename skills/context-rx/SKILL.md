---
name: context-rx
description: "仅在用户显式调用时使用：给 Agent 做上下文体检、开瘦身方案（Context Rx，Rx 是处方），按情况选一段现成的提示词。初始化时先配好 Agent（Claude Code、Codex、AGY、Cursor、Grok Build、Kimi Code、Qoder）的全局守则，再给项目写 AGENTS.md；或给用了一段时间的项目做指令体检和省 token（读不读得到、重复、超限、按目录分层、没用的或放错级别的 MCP 和技能、没用的内置工具、工具搜索、缓存命中和击穿）；也可以只看用量数据，可指定时间段。Claude Code、Codex 每次都出离线 HTML 报告，其余 Agent 只查规则；先给方案，经同意再改，有备份可撤销。"
disable-model-invocation: true
metadata:
  version: "36.9"
  updated: "2026-12-16"
---

# Context Rx（上下文体检）

**Language:** decide it before the first line of your reply, including the opener. If the user's own instructions name a reply language (said in this chat, a global or project rule, or the Claude Code `language` setting), use it. Otherwise use the language of the user's message, even a short English command such as "token checkup recheck". This Skill is written in Chinese; that says nothing about the user's language. Run the scripts with the matching `--lang en` or `--lang zh`. Details: "语言" below.

本 Skill 是 Agent 的检查、统计和优化工具，只存几段提示词和两个脚本：`scripts/usage_report.py`（只读统计：常驻开销、读到的文件、工具、用量、缓存、数据面板、渐进式披露）和 `scripts/render_report.py`（出离线 HTML 报告，最上面是体检分（0–100，五档，算法见 references/report.md），下面两页：“体检结论”写问题分析、待做、收益；“数据分析”写按天、按小时、模型、子代理的用量）。只数 token 和次数，不算钱。先判定情况，只读对应的那几段，照它做。共同目标：用更少的上下文，保住模型的注意力。具体是：当前 Agent 读到该读的规则，规则之间不冲突、照着做得到；常驻内容只留每次都要的，只管某个子目录的放进那个子目录，其余挪到文档按需读；每次开新会话少花 token；给出现在的数据和改完的预计。用户的显式指令优先于本 Skill。

## 语言

回复、报告、终端摘要都用用户的语言。固定文字只有中文、英文两套：用户用别的语言时，回复照用户的语言写，报告用英文。按这个顺序定语言：

1. 用户自己的指令写明的回复语言：在会话里点明的（例如“用英文”“in English”），全局或项目指令里写的，或 Claude Code 的 `language` 设置。
2. 用户在这次会话里说话用的语言。只看用户自己写的字：本 Skill、项目指令文件、日志和报告是中文，都不算；只写了几个英文词（例如 token checkup recheck）也算英文。
3. 会话里用户只打了 `/context-rx`，没说过别的话：先跑 `python3 <本 Skill 目录>/scripts/render_report.py --which-lang`，它打印 `zh` 或 `en`（按系统语言），再写开场。命令失败（例如没有 Python）时用英文。

定下来以后，每次跑 `render_report.py` 都加 `--lang zh` 或 `--lang en`。待做清单里给用户看的文字（`what`、`why`、`detail`、`risk`、`steps`、`notes`、`causes`、`fixes`、`checked`）用同一种语言写；`advice` 是固定代码，照 report.md 写，不翻译。英文的固定写法和指令词见 report.md“英文”一节。

## 开场

第一次调用工具之前（上面第 3 种情况除外），先在回复正文里原样写这四行（不用命令打印，命令输出会被折叠），再做别的。按上面定下的语言选一组，不要两组都写。语言是中文：

> Context Rx 能做三件事：
> 1. 新项目初始化：写好 AGENTS.md。
> 2. 定期体检：每隔几周跑一次，找出白花的 token。
> 3. 只看数据：可以指定时间，例如“只看数据分析，从 11-20 到 12-06”。

语言是英文（或别的语言，照意思译）：

> Context Rx can do three things:
> 1. Set up a new project: write AGENTS.md.
> 2. Regular checkup: run it every few weeks to find wasted tokens.
> 3. Usage data only: you can give a period, for example "usage data only, from 11-20 to 12-06".

## 选择情况

当前 Agent：用户点名的那个；没点名时，就是正在运行本 Skill 的这个，看系统提示里的产品名判断。支持七个：Claude Code、Codex、AGY（Antigravity）、Cursor、Grok Build、Kimi Code、Qoder。定下以后读 [references/agents.md](references/agents.md)，只看这个 Agent 那一行：它的规则文件、技能目录、MCP 配置、单次命令，以及能不能量 token。只有 Claude Code、Codex 能跑两个脚本；其余几个只查规则，不出 HTML 报告。判不出，或用户一句话里提到几个 Agent，先问这次管哪一个。

整次运行只量、只查、只改当前 Agent 和当前项目：不跑别的 Agent 的命令，不读它们的日志，不给它们出改动项。例外：为合并守则（agent-init.md），可以只读别的 Agent 的守则文件和配置；在 AGY 里数共用技能的用量（optimize.md 第 1 节），可以只读 Claude Code、Codex 的日志。量不了 token 的 Agent 不借别的 Agent 的日志来量。

用户只要看数据（“只看数据分析”“看看用量”“usage data only”，可带时间段）：不查问题、不出方案，照 [references/report.md](references/report.md)“只看数据”跑一次脚本，照抄终端结论两行，结束。当前 Agent 量不了 token 时，只回一句“<Agent> 量不了 token，只能查规则”，结束。

用户要复查（“token 体检复查”“复查”“recheck”）：照 [references/report.md](references/report.md)“复查”跑一次脚本，结束。当前 Agent 量不了 token 时，按定期体检做。

其余按顺序判断：

1. 当前 Agent 要不要初始化：读 [references/agent-init.md](references/agent-init.md) 判情况。A、B 出 Agent 初始化的项。
2. 当前 Agent 要不要优化：C 时核对守则同步，再按 [references/optimize.md](references/optimize.md) 查改当前 Agent 全局文件的项。
3. 项目要不要初始化：项目里没有 AGENTS.md，也没有 CLAUDE.md，读 [references/init.md](references/init.md)。
4. 项目要不要优化：项目已有指令文件，按 [references/optimize.md](references/optimize.md) 查改项目里文件的项。只有 CLAUDE.md、没有 AGENTS.md 时也走这一步，在方案里说明。

四步都查完，合成一份方案，分“Agent”和“项目”两部分，Agent 在前；用户回一次就够。用户只要其中一部分（例如“只体检这个项目”“只初始化 AGY”）时，只做那几步，方案末尾写一行“没查：…”。

## 共用约束

1. 先给方案，再改。方案逐项写：改什么、每次开新会话约省多少 token、为什么；改了会出问题的写清后果；改哪个文件、具体改哪几行，用户回“明细”时列。只写 token 数和次数，不写价格、额度和 30 天消耗。用户明确同意后再写；只同意其中几项，就只改那几项。初始化、体检、没问题，都出一份报告，写到 `~/.local/state/context-rx/reports/`，这是方案的一部分，不算改文件。不跑脚本的 Agent（agents.md 第 1 节）不出报告，方案只写在回复里。
2. 改已有文件之前先备份到 `~/.local/state/context-rx/backups/<YYYYMMDD-HHMMSS>/`：家目录里的文件按相对 `~` 的路径放，家目录外的按绝对路径放在 `abs/` 下。不放 `/tmp` 或 `$TMPDIR`，系统几天后会清掉。改完在回复里写出撤销命令（逐个 `cp` 回原处）；新建的文件单独列出，撤销时删不删由用户定。在 Codex 里，备份目录、`~/.claude`、`~/.codex`、`~/.gemini`、`~/.config/agents` 和项目里的 `.codex/` 在沙箱外或只读：被拒时按 Codex 的流程申请提权（这不算重试），不把备份改放到临时目录。
3. 当前 Agent 有没有读到某个文件，以会话日志为准，不凭印象：Claude Code 读不读 AGENTS.md，要看当前目录和上级目录有没有 CLAUDE 系文件，不同版本也可能不一样。Claude Code、Codex 以外的 Agent 日志读不了，以让它复述规则原文为准（命令见 agents.md 第 4 节）。查法见各段。
4. token 数写“约”。按字数估算往往偏少（实测少估 20%–40%），只用来排先后；省了多少，改完用实测对比。
5. 只在 Claude Code 记忆里的内容，挪进会提交到仓库的文件之前，先告诉用户。
6. 不删文件。CLAUDE 系文件的共用内容挪进 AGENTS.md 后，留一行指向它的 `@` 引用（相对路径按这个文件所在目录算），Claude Code 专属规则留在引用下面，不清空文件；其他文件清空或挪走前先列给用户。不做 Git 写入。
7. `~/.claude/settings.json`、项目的 `.claude/settings*.json`、`~/.claude.json`、`~/.gemini/settings.json`，以及 agents.md 第 3 节列的全局和项目 MCP 配置文件，里面常有令牌和密钥：不用 `cat` 或整份读取，只用 `python3` 或 `jq` 取要看的那个键；改的时候也只用脚本增删那个键，其余原样写回。不输出会话正文和配置里的值，只说文件名、行号、服务名和数字。
8. 改别的 Agent 也用的东西时，确认它们还读得到、还能用：项目 AGENTS.md 和 CLAUDE 系文件、共用文件 `~/.config/agents/AGENTS.md`、`~/.agents/skills/`（谁读见 agents.md 第 3 节）、链接到别处的技能目录。只按 agents.md 第 2、3 节的读取规则静态核对，在方案里标“Codex 未实测”这类字样；可以列一行提醒，不给它们出改动项。例外：挪走当前 Agent 也读的用户级技能（optimize.md 第 2 节第 3 项）照样出项，风险格写清哪个 Agent 也受影响。
9. 两个脚本要 Python 3.8 或更高版本，只用标准库。第一次运行脚本前先跑 `python3 --version`（Windows 上可能叫 `py` 或 `python`）。没有 Python，或版本低于 3.8：不改用别的办法手算数字；告诉用户“量数据要 Python 3.8 或更高版本”，给出安装办法（python.org 官方安装包；macOS 也可以装 Xcode 命令行工具；Linux 用系统的包管理器），再问要不要先只查规则文件、不出数字。

## 输出与完成标准

- 改完的回复写明：改了什么、备份在哪、撤销命令、改前和改后的实测数字（没实测的写“未实测”和原因）；删、挪了规则内容的，写关键规则改前、改后各答对几条。
- 写得短、直观：结论放第一行，能用表就用表，不复述过程（不写读了哪段）。按 ASD-STE100 写，字数和行数上限见 references/report.md。优化段的方案照 references/report.md 写（数据进 HTML 报告，终端只留结论、待做、下一步），最终汇报照 references/apply.md。
- 用户没同意的项不改，在回复末尾列为“未改”。

## 失败与停止

- 备份失败、要改的那几个键或段落在出方案后被别人改过、或范围超出用户同意的项：停下，报告现场，不重试、不绕过。`~/.claude.json` 整个文件 Claude Code 会自己改写，只比要改的那个键。
