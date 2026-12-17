<!--
文档版本：7.1
最后更新：2026-12-17
-->

# skill-repo

[English](#english)

`skill-repo` 是 yitong 发布的开源 Skill 集合。每个 Skill 都放在独立目录中，并附带自己的使用说明、版本记录和许可证。

## 已发布 Skills

- [protein-intake-calculator](skills/protein-intake-calculator/README.md)：为适用范围内的健康成年人计算每日蛋白质目标，并换算成三餐与常见食物份量；支持常见公制和英制身高体重。
- [context-rx](https://github.com/yitong-expj/context-rx)：给 Claude Code、Codex 做上下文体检，找出每次开会话白花的 token，出离线报告和瘦身方案，经你同意才改；支持中文、英文。**已搬到独立仓库 [yitong-expj/context-rx](https://github.com/yitong-expj/context-rx)**；这里的 [`skills/context-rx`](skills/context-rx/README.md) 停在 36.9，不再更新。

## 如何使用

1. 打开 [Skills](skills/README.md) 选择一个 Skill。
2. 先阅读该目录中的 README，确认适用范围、限制和安装方法。
3. 安装后按示例使用；涉及健康、安全或外部服务时，先满足该 Skill 写明的前提。
4. 遇到问题时，提交可复现步骤、环境信息和不含凭据的错误输出。

## 许可证

本仓库不使用覆盖所有目录的统一许可证。每个 Skill 的许可范围以其目录中的 `LICENSE` 为准。

## English

`skill-repo` is a collection of open-source skills published by yitong. Each skill has its own folder with a README, a changelog and a license.

- [context-rx](https://github.com/yitong-expj/context-rx): a context checkup for Claude Code and Codex. It finds the tokens that every session wastes, writes an offline report and a plan, and changes files only after you agree. Replies in English or Chinese. **Moved to its own repository, [yitong-expj/context-rx](https://github.com/yitong-expj/context-rx)**; the copy in [`skills/context-rx`](skills/context-rx/README.en.md) stays at 36.9 and gets no more updates.
- [protein-intake-calculator](skills/protein-intake-calculator/README.md): works out a daily protein target for healthy adults and turns it into meals and common food portions. Chinese only.

There is no single license for the whole repository. Each skill is licensed by the `LICENSE` file in its folder.
