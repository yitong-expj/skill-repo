<!--
文档版本：2.2
最后更新：2026-08-31
-->

# protein-intake-calculator

这个 Skill 用大白话帮助健康成年人估算每天应摄入的蛋白质，并把目标换算成三餐和常见食物份量。

## 版本状态

公开版本 1.2 已弃用：该版本对“年龄未回答或不确定”场景的指令存在歧义。请使用 1.3。`protein-intake-calculator` 仍在维护，历史 1.2 Tag 保留并可继续读取。

## 适用范围

只有同时满足以下条件时才会计算：

- 年满 18 岁；
- 没有处于孕期或哺乳期；
- 明确确认没有已知慢性病、长期用药、重大手术史或医生提出的特殊饮食要求。

年龄或健康状况没有回答、不能确认或命中任一不适用条件时，Skill 会停止计算并建议寻求合适的专业帮助。年龄缺失时不会套用成人年龄默认值。它不提供疾病营养计算、诊断、处方或肾脏风险科普，也不能替代医生或临床营养师。

## 支持的单位

- 体重可用 kg／公斤／千克，或 lb／lbs／磅。
- 身高可用 cm／厘米、总英寸，或 `5 ft 9 in` 这样的英尺加英寸。
- Skill 会先换算为 kg／cm，再执行输入边界、BMI 和蛋白质计算；使用英制时会在结果中显示换算。
- 单位没写清、同一字段互相矛盾，或使用“斤”、stone 等未支持单位时，Skill 会要求确认而不会猜测。

## 安装

在 Codex 中调用 `skill-installer`，并提供以下 GitHub 目录：

```text
https://github.com/yitong-expj/skill-repo/tree/protein-intake-calculator/1.3/skills/protein-intake-calculator
```

也可以从 `protein-intake-calculator/1.3` Tag 克隆仓库，再把 `skills/protein-intake-calculator` 目录复制到 Codex 的 Skills 目录。安装后重新开始会话，使宿主重新发现 Skill。

## 使用示例

公制输入：

```text
我 32 岁，身高 175.26 cm，体重 69.85322498 kg，目标是保持；我没有慢性病，不长期吃药，没有做过重大手术，医生也没有特殊饮食要求。每天应该吃多少蛋白质？
```

等价英制输入：

```text
我 32 岁，身高 5 ft 9 in，体重 154 lb，目标是保持；我没有慢性病，不长期吃药，没有做过重大手术，医生也没有特殊饮食要求。每天应该吃多少蛋白质？
```

也可以在结果后补充运动情况，让 Skill 按同一套规则生成精修结果。若没有明确回答年龄或健康状况，或者说明了孕期、哺乳期、慢性病等不适用情况，Skill 应停止计算而不是给出克数。

## 数据与限制

- 常见食物的默认换算使用 USDA FoodData Central SR Legacy 非品牌记录；包装食品以实际营养成分表为准。
- 结果是面向健康成年人的一般信息，未经过针对个人的医学或营养专业评估，也不能证明结果适合所有人。

数据许可说明见 [USDA FoodData Central API Guide](https://fdc.nal.usda.gov/api-guide/)。

## 许可证

本目录中的原创 Skill、说明和版本记录采用 [MIT License](LICENSE)，权利人为 yitong。USDA FoodData Central 数据的权利边界以其官方说明为准。
