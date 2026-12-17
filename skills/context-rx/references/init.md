<!--
版本：4.3
更新时间：2026-12-16
4.3：各 Agent 的全局文件和读法改查 agents.md；`--agent` 不再写死 claude；不跑脚本的 Agent 把草稿写在回复里。
4.2：结论里的合计由脚本按草稿原文算。
4.1：命令加 --lang（语言规则见 SKILL.md“语言”）。
3.2：下一步只给“执行”的说法。
3.1：草稿放进离线 HTML 报告（render_report.py --init），终端照 report.md 三段写。
-->

# 初始化：给还没有指令文件的项目写 AGENTS.md

何时读：SKILL.md“选择情况”第 3 步。共用约束以 SKILL.md 为准。

## 1. 先查

- 项目是不是 Git 仓库，仓库根在哪。Claude Code 以外的 Agent 只读仓库根到当前目录的规则文件（agents.md 第 2 节）：仓库根以上的上级目录里有规则时，列给用户，问要不要抄进项目或放进当前 Agent 的全局文件。
- 当前 Agent 的全局文件（agents.md 第 2 节）和共用文件 `~/.config/agents/AGENTS.md` 已有的规则，项目里不重复写。
- 项目里已有的旧指令（`.cursorrules`、`CONTRIBUTING.md`、README 里的约定），挑出仍然有效的。

## 2. 写什么，不写什么

- 写：构建、测试、运行命令。每条都要有出处（哪个文件哪一行，或你实际跑通过）；查不到的不写，列给用户。
- 写：稳定的、不看代码猜不到的约束和目录说明。
- 不写：历史、会变的事实（地址、版本、服务状态）、通用编程常识、模型本来就会做的事。
- 长内容（接口表、长清单）放 `docs/`，AGENTS.md 里用一行普通链接写明什么时候读。关键规则放前面，全文远小于 32 KiB（Codex 读的项目里各层 AGENTS.md 合计默认只读前 32 KiB，全局文件另算）。

骨架（不适用的节整节删掉）：

```markdown
# <项目名>

<一两句：这个项目是做什么的。>

## 构建与验证

- <命令>：<什么时候跑>

## 约束

- <稳定、不显然的规则>

## 文档

| 什么时候读 | 文件 |
|---|---|
| <触发条件> | `docs/<文件>.md` |
```

## 3. CLAUDE.md

- Claude Code 默认（2.1.312 实测）：当前目录和各级上级目录里只要有一个非空的 `CLAUDE.md`、`.claude/CLAUDE.md` 或 `CLAUDE.local.md`，就只读 CLAUDE 系文件，不读 AGENTS.md；一个都没有时才读 AGENTS.md。上级目录一直算到磁盘根：`~/CLAUDE.md` 算，`~/.claude/CLAUDE.md` 不算。
- AGY、Codex、Kimi Code、Qoder 不读 CLAUDE.md；规则要写在 AGENTS.md 里它们才读得到。Grok Build 和 Cursor 命令行两种都读（agents.md 第 2 节）。
- 所以：当前 Agent 是 Claude Code，且上级目录有 CLAUDE 系文件或要写只对 Claude Code 生效的规则时，同时在项目根建 CLAUDE.md，首行写 `@AGENTS.md`，Claude Code 专属规则写在它下面；否则只建 AGENTS.md。当前 Agent 不是 Claude Code、而上级目录有 CLAUDE 系文件时，在方案里列一行提醒（Claude Code 会读不到 AGENTS.md），不建。
- 写完核对：Claude Code 以外的 Agent，用 agents.md 第 4 节的单次命令，让它不用工具复述 AGENTS.md 里的一句原文。Claude Code 请用户开一个会话随便说一句，再看 `~/.claude/projects/` 下与项目路径对应的目录（项目绝对路径里字母和数字以外的字符都换成了 `-`）里最新的 `.jsonl`：`attachment.type` 为 `instructions` 的记录里，`files[].path` 有没有 AGENTS.md（或经 CLAUDE.md 引用进来）。

## 4. 给用户看，再写

- 把草稿写进待做清单，出一份初始化报告。每个要写的文件一项（`kind` 写 `rules`，`add` 写这个文件约多少 token），草稿全文放 `drafts`（结论里“约多少 token”的合计由脚本按草稿原文算），查到但没写进去的放 `left_out`，在项目目录运行（`--agent` 照 agents.md 第 1 节写：Claude Code 写 `claude`，Codex 写 `codex`）：

  ```bash
  python3 <本 Skill 目录>/scripts/render_report.py --agent <claude|codex> . --lang <zh|en> --init --open --plan - <<'EOF'
  {"items": [{"no": 1, "kind": "rules", "what": "写 AGENTS.md", "detail": "写构建命令、约束、文档路由。", "add": 900, "advice": "✅"}],
   "drafts": [{"name": "AGENTS.md", "tokens": 900, "text": "<草稿全文>"}],
   "left_out": ["历史背景：放 docs/BACKGROUND.md"]}
  EOF
  ```

  报告写“这次做什么”、草稿、写完后每次开会话预计先读多少。有 Agent 初始化的项（agent-init.md）时，写进同一份清单。
- 不跑脚本的 Agent（agents.md 第 1 节）不出报告：终端照下一条写三段，结论写“新项目 · 要写 N 个文件 · 约多少 token（估算）”，草稿全文放在 🛠️ 待做表的下面，每个文件一个代码块。
- 终端照 report.md 的三段写：📌 照抄脚本的“终端结论”两行；🛠️ 列要写的文件，每条命令附出处；👉 写“回 **执行**：我按草稿写文件。草稿要改哪里，直接说。”等用户同意再写。
- 新建文件不用备份；要覆盖已有文件的，按 SKILL.md 先备份。

## 5. 常见错误

- 把 README 和代码里一眼能看到的东西都抄进来：常驻内容变胖，每次开新会话都多花 token。
- 命令写了但没出处，跑不通。
- 凭印象断定 Claude Code 读或不读 AGENTS.md。它读不读，取决于当前目录和上级目录有没有 CLAUDE 系文件。
