---
name: qunce
description: Use when the user writes “用群策帮我…” or “…用群策处理”, or explicitly invokes qunce for a question that needs researched multi-perspective thinking before execution.
category: autonomous-ai-agents
version: 1.2.1
author: Local AI Work System
license: MIT
user-invocable: true
metadata:
  hermes:
    tags: [qunce, multi-agent, decision, six-thinking-hats]
    related_skills: []
---

# 群策 v0.3：全域三模型六帽入口

## Overview

群策是思考与决策层，不负责施工执行。当前总控只负责编排，必须调用真实的 GPT、Gemini、Claude 席位，禁止一人模拟多视角。

## Trigger Contract

只接受以下两种自然语言触发：

1. 前置式：`用群策帮我<问题>`
2. 后置式：`<问题>用群策处理`

识别后只去掉触发短语及相邻的空格、冒号或逗号，其余问题原文保持不变。显式 `/qunce` 调用继续兼容。

仅提到“群策”、询问群策本身、引用示例或讨论系统规则时不得触发。例如“群策现在怎么工作”是普通提问，不启动流水线。

## Single Runtime Source

单一运行真源是本仓库检出的 `脚手架/HERMES.md`。运行前必须把仓库内的 `脚手架` 绝对路径设为 `QUNCE_ROOT`：

```text
$QUNCE_ROOT/HERMES.md
```

每次运行前必须完整读取该文件，并以其中 v0.3 流程、红线、模型职责和失败出口为准。各端 SKILL.md 只提供入口，不复制第二套运行流程。

## Role Boundary

| 帽子 | 模型 | 固定职责 |
|---|---|---|
| 蓝帽 + 前置红帽 | GPT | gate、开题、按需调帽、证据裁决、区分原话与假设 |
| 白/黑/黄/绿帽 | Gemini | 事实、反证、价值、替代路径；固定职责、按需启用 |
| 终审红帽 | Claude | 用户适配审计与薄包装配 |

只有用户能盖 `[fit-checked]`。Claude 不可用时按运行真源切换 `gpt-5.6-sol high` 并挂 `synth 降级` 雷。

## Runtime Steps

1. 定位脚手架并静态预检：

   ```bash
   test -n "$QUNCE_ROOT"
   ROOT="$QUNCE_ROOT"
   test -f "$ROOT/HERMES.md"
   cd "$ROOT"
   bash bin/preflight.sh
   ```

   完成标准：预检 0 项失败；该命令不调用模型。

2. 完整读取 `$ROOT/HERMES.md`，确认标题为 v0.3。把去掉触发短语后的问题原文传给 `new_run.sh`，照 HERMES 的顺序执行。

   完成标准：`gate → opener → hats → aggregate → synth → assemble` 全部由脚手架驱动，总控没有模拟任何思考席位。

3. 交付 `runs/<run>/薄包.md` 全文，附件只给路径。用户拍板前不生成 `[fit-checked]`，不自动进入群力。

   完成标准：薄包机检通过，且没有触发执行阶段。

## Efficiency and Testing

- Gemini 四帽按需启用；白帽先行，启用的黑/黄/绿共享 opener 和白帽卡后并行。
- 普通完整题最多 8 次模型调用，不按 Gemini 发言数量投票。
- 静态测试不调用模型。
- 测试 synth 必须设置 `QC_TEST_SYNTH_WITH_GPT=1`；Claude 只用 `bash bin/preflight.sh --ping-claude` 做最短连通检查。
- 用户已批准直接全域发布；不得把 A/B 测试作为启用前置，也不得自行启动 A/B。

## Failure Exits

- 当前总控无权读取或写入脚手架：请求一次精确路径权限；未获准则停止，不得退回单 Agent 模拟。
- 脚手架或 `HERMES.md` 缺失：报告准确路径，不在各端重建副本。
- 静态预检失败：报告失败项，不调用模型。
- 帽子缺席、模型降级、预算触顶或薄包机检失败：完全执行 `HERMES.md` 的挂雷与停止规则。

## Common Pitfalls

1. 把“群策”任意出现都当触发——只有两种用户句式或显式 `/qunce` 才触发。
2. 总控自己补席位——任何权限或模型失败都不能成为单 Agent 模拟的理由。
3. 把所有历史默认值带入新问题——只继承与当前问题直接相关的默认约束。
4. 群策结束后自动施工——群策只交付薄包，不自动进入群力。

## Verification Checklist

- [ ] 命中两种触发式之一，并正确提取问题原文
- [ ] 已读取单一 `HERMES.md` v0.3 真源
- [ ] 静态预检 0 项失败
- [ ] 总控没有模拟任何思考席位
- [ ] 只继承与当前问题直接相关的默认约束
- [ ] 薄包机检通过且未伪造 `[fit-checked]`
- [ ] 未自动进入群力
