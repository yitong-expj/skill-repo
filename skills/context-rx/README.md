<!--
文档版本：1.7
最后更新：2026-12-16
说明：公开版 README 草稿。导出公开成品时放进包根目录，私有仓不装进安装包。
1.7：版本号改为 36.9；加“只查规则”的 5 个 Agent（徽章、要先装什么、安装、用法）。
1.6：版本号改为 36.8；徽章加 skills.sh 安装数。
1.5：中文名改为“上下文体检”；版本号改为 36.7。
1.4：标题下加 4 个徽章（版本、许可证、Python、支持的 Agent）。
1.3：首屏加报告截图和一行安装命令；加“看它怎么工作”“验证安装”；问题一节改用实测例子。
-->

# context-rx（上下文体检）

> **已搬家**：context-rx 已搬到独立仓库 [yitong-expj/context-rx](https://github.com/yitong-expj/context-rx)。这里停在 36.9，不再更新。新安装命令：`npx skills add yitong-expj/context-rx -g -a claude-code -a codex`（会覆盖从这里装的旧版）。

[![version](https://img.shields.io/badge/version-36.9-blue)](CHANGELOG.md) [![license: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE) [![python 3.8+](https://img.shields.io/badge/python-3.8%2B-3776AB?logo=python&logoColor=white)](#要先装什么) [![works with Claude Code | Codex](https://img.shields.io/badge/works%20with-Claude%20Code%20%7C%20Codex-D97757)](#安装) [![rules check: AGY | Cursor | Grok | Kimi | Qoder](https://img.shields.io/badge/rules%20check-AGY%20%7C%20Cursor%20%7C%20Grok%20%7C%20Kimi%20%7C%20Qoder-8A8A8A)](#要先装什么) [![skills.sh](https://skills.sh/b/yitong-expj/skill-repo)](https://skills.sh/yitong-expj/skill-repo/context-rx)

[English](README.en.md)

给 Claude Code、Codex 的上下文做体检：找出 AI 每次都要白读的内容，减掉它。

![体检报告首屏：体检分 52 分，属于“浪费”档；扣分来自开会话先读太多（−14 分）和会话太长（−34 分）](assets/report-zh.webp)

<sub>作者一个真实项目的体检报告。项目名和路径已替换。</sub>

```bash
npx skills add yitong-expj/skill-repo --skill context-rx -g -a claude-code -a codex
```

[安装](#安装) · [看它怎么工作](#看它怎么工作) · [实测效果](#实测效果) · [数据和隐私](#数据和隐私)

Rx 是处方符号。它的做法和看病一样：先体检，再开方；你同意后才动手，改之前先备份。

## 它解决什么问题

每开一个新会话，你还没说话，AI 已经先读了一大包固定内容：系统说明、工具说明、规则文件（AGENTS.md、CLAUDE.md）、记忆（MEMORY.md）、技能和 MCP 清单。之后你每发一条消息，这包内容都要再读一遍。

这包里用不上的部分，每条消息都在白花 token；规则越杂，AI 也越容易漏看真正要紧的那几条。

举个例子：作者的一个项目，每条消息都要先读 49,208 token。体检发现其中约 17,000 是白读的：4 个 30 天没用过的内置工具、10 个只在别的项目用的技能、一份太长的记忆索引。改完后降到 32,257 token（⬇️ 34%），之后每条消息都少读这么多。

## 它能做四件事

| 做什么 | 什么时候用 | 怎么说 |
|---|---|---|
| 初始化 | 新项目还没有 AGENTS.md；或新装了一个 Agent | “初始化” |
| 定期体检 | 项目用了一段时间，每隔几周查一次 | “体检” |
| 复查 | 体检改完 7 天后 | “复查” |
| 只看数据 | 只想看用量，不要方案 | “只看数据分析，从 11-20 到 12-06” |

体检会查：

- 30 天里一次没用过的内置工具、MCP、技能；
- 重复的规则、放错层级的规则（只管某个子目录的却写在根目录）；
- MEMORY.md 超过上限、后半截 AI 根本读不到；
- 工具搜索有没有开、缓存命中多少、会话是不是拖得太长。

每次都出一份离线 HTML 报告。报告最上面是**体检分**（0–100）：每 100 个 token 里，有多少没超出基准值。分五档：95 分以上很省，80 以上还行，65 以上偏多，50 以上浪费，50 以下严重浪费。下面每项写现在多少、基准值多少、差多少，再列待做和预计能省多少。

## 看它怎么工作

在 Claude Code 里输入：

```text
/context-rx 帮我体检一下，能省的省掉
```

它先量 30 天的日志，写好离线报告（就是开头那张图），再在会话里回你结论和待做。下面是开头那个项目的真实回复，待做只摘了 5 项（共 14 项）：

> **📌 老项目 · 体检分 52 🟠 浪费 · 严重 2 项 · 中等 1 项 · 待做 14 项 · 每次开会话先读 46,848 → 36,898 token（🟢 ⬇️ 21%）**
>
> | # | 做什么 | 省多少 | 类型 |
> |---|---|---|---|
> | 1 | 全局：停用 blender、Mureka 两个 MCP | 每次 1,500 | 自动执行（你定） |
> | 4 | MEMORY.md 瘦身 | 每次 6,100 | 自动执行 |
> | 5 | 停用 ReportFindings、ListAgents | 每次 1,250 | 自动执行 |
> | 6 | 本项目关 gen-video、dataviz 等 5 个技能 | 每次 1,100 | 自动执行 |
> | 12 | 一个任务开一个会话；换任务前先 /clear | — | 你来执行 |
>
> 1. 回 **执行** 加编号，例如“执行 1”：我只改你点的项。改前备份，改完再出一份报告给你对比。
> 2. 回 **全部执行**：我改 1、4、5、6、11、13、2、3、7、8、9、10。

回复里的 ⬇️ 21% 只算改文件能省的部分；报告里的“少重读约 44%”还算上了第 12 项，也就是改用法省下的部分。

到这一步，它没改任何文件。接下来：

1. 你回“执行 1 4”（只改这几项）、“全部执行”或“明细 4”（先看第 4 项具体改哪几行）。
2. 它备份后再改，给出撤销命令。
3. 你新开一个会话随便说一句，回来说“开好了”。它实测改后的数字，出改后报告。
4. 7 天后说“复查”，看效果有没有保持住。

## 实测效果

| 项目 | 改了什么 | 每次开会话先读 |
|---|---|---|
| 真实项目 A | 停用 5 个没用过的工具和 2 个 MCP，MEMORY.md 瘦身 | 51,597 → 31,301 token（⬇️ 39%） |
| 真实项目 B | 停用 4 个工具，本项目关 10 个只在别处用的技能，MEMORY.md 索引改短 | 49,208 → 32,257 token（⬇️ 34%） |

数字都来自改前、改后新开会话的日志，不是估算。只有作者自己的两个项目，你的项目省多少要看它现在有多少“白读”的内容。

请先看清这几点：

- **有一部分减不掉。** Claude Code 什么都不配，每次也要先读约 18,000 token。它能减的只是你自己加上去的部分。
- **体检本身也花 token。** 项目常驻内容本来就少时，可能不划算。
- **它不是“离了它 AI 就做不到”。** 作者做过对照：只对 AI 说一句“帮我省 token”，结果和用它差不多，它反而多花了 token。它的价值是做法稳定（例如不会漏开工具搜索、读没读到以日志为准）、有报告、能撤销、能复查。
- **扣分大多来自会话太长。** 作者 5 个项目的体检分在 51–68 之间，扣分约七成来自会话太长。这部分改文件改不了，要改用法：一个任务开一个会话。

## 要先装什么

- Claude Code 或 Codex：能量 token，出报告。
- AGY（Antigravity）、Cursor、Grok Build、Kimi Code、Qoder 也能用，但只查规则文件、技能和 MCP，不量 30 天用量，不出报告。AGY 和 Cursor 能量出每次开会话先读多少。Grok Build、Kimi Code、Qoder 作者还没实测过。
- Python 3.8 或更高版本。两个脚本只用 Python 自带的库，不用另外装包。3.8、3.9、3.14 实测可用。
- 系统：只在 macOS 上测过。Linux、Windows 没测；`--open` 自动打开报告只支持 macOS，其他系统要自己打开报告文件。

没有 Python 时，它不会手算数字，会告诉你怎么装，再问要不要先只查规则文件。

## 安装

用 [skills](https://github.com/vercel-labs/skills) 命令行一次装到 Claude Code 和 Codex（要 Node.js 22.20 或更高版本）：

```bash
npx skills add yitong-expj/skill-repo --skill context-rx -g -a claude-code -a codex
```

不用 Node 时，手动把整个 `context-rx` 目录放到技能目录里：

| Agent | 用户级（所有项目都能用） | 只在某个项目里用 |
|---|---|---|
| Claude Code | `~/.claude/skills/context-rx/` | `<项目>/.claude/skills/context-rx/` |
| Codex | `~/.agents/skills/context-rx/` | `<项目>/.agents/skills/context-rx/` |

例如：

```bash
git clone https://github.com/yitong-expj/skill-repo.git
mkdir -p ~/.claude/skills
cp -R skill-repo/skills/context-rx ~/.claude/skills/context-rx
```

装到 Codex 的那份（`~/.agents/skills/`），AGY、Cursor、Grok Build、Kimi Code 也读得到。Qoder 要另装：命令末尾加 `-a qoder`，或手动放到 `~/.qoder/skills/context-rx/`。

装好后新开一个会话。

### 验证安装

1. 在终端运行下面这条命令。装到哪个 Agent，就会打出那一行版本号，例如 `version: "36.9"`：

   ```bash
   grep -H 'version:' ~/.claude/skills/context-rx/SKILL.md ~/.agents/skills/context-rx/SKILL.md
   ```

2. 在 Claude Code 里新开一个会话，输入 `/`。补全列表里能看到 `context-rx`，就说明它读到了。

## 用法

它只能手动调用，AI 不会自己触发它。

- Claude Code：`/context-rx 帮我体检一下，能省的省掉`
- Codex：`$context-rx 这个项目还没有 AGENTS.md，帮我初始化一份`
- Cursor：`/context-rx 帮我体检一下规则`

体检之后怎么改、怎么复查，见[看它怎么工作](#看它怎么工作)。

## 语言

回复和报告有中文、英文两套。它按这个顺序定用哪种：

1. 你的指令里写明的回复语言（会话里说的、全局或项目规则里写的，或 Claude Code 的 `language` 设置）；
2. 你这句话用的语言；
3. 只输入 `/context-rx`、没写别的话时，用系统语言。

用别的语言问，它用那种语言回复，报告用英文。语言不对时，直接说“用中文”或“in English”。

## 它会改什么，不会改什么

只改你同意的项。可能改到：项目的 AGENTS.md、CLAUDE.md，Claude Code 的 MEMORY.md，Claude Code 和 Codex 的设置文件（停用工具、MCP、技能，开工具搜索）。

它不会：

- 删除任何文件；
- 做 Git 提交或推送；
- 替你决定会影响别的项目的事（例如全局停用一个技能），这类项一律标“你定”。

## 和 context-xray 有什么不同

[context-xray](https://github.com/BuilderIO/agent-native) 也分析 AI 的上下文花在哪，也打 0–100 分。作者读过它的源码，没有运行过。两者的主要区别：

| | context-rx | context-xray |
|---|---|---|
| 看什么 | 每次开会话先读的固定内容，加上会话用量 | 会话里上下文花在哪 |
| 给什么 | 具体改哪个文件、哪几行，你同意后它来改 | 提示词和用法上的建议 |
| 改文件 | 改，先备份、给撤销命令，7 天后复查 | 不改你的规则和配置 |
| 运行环境 | Python 3.8+ | Node.js |

只想看会话里哪里花得多，两个都能用；想把多出来的固定内容真正减掉，用 context-rx。

## 数据和隐私

- 两个脚本只读本机的会话日志和配置，不联网。
- 报告写在 `~/.local/state/context-rx/reports/`，备份写在 `~/.local/state/context-rx/backups/`。
- 设置文件里常有密钥。它只用脚本读、改要动的那个键，不整份读出，也不在回复里输出密钥。带密钥的 MCP 配置不会挪进会提交到仓库的文件。

## 撤销和卸载

- 撤销某次改动：照它给出的撤销命令，把备份拷回原处。`~/.claude.json` 不要整份拷回，只恢复改过的那个键。
- 卸载：删掉技能目录里的 `context-rx`。报告和备份在 `~/.local/state/context-rx/`，要不要删由你定。

## 已知限制

- 它读的是 Claude Code、Codex 内部的会话日志格式。工具升级后格式可能变，数字就会不准。
- 提示词是中文写的。回复和报告支持中文、英文；英文文字没有经过英语母语者审读，欢迎指正。
- 模型选语言偶尔会选错，说一句“in English”就能纠正。
- 项目初始化、用 Codex 做体检，都还没有做过系统评估。

## 许可证

MIT，见 [LICENSE](LICENSE)。
