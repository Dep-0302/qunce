# 群策 · 六帽调度脚手架 v0.3（候选）

> 当前运行纪律以 `HERMES.md` v0.3 为准。用户已明确免除 A/B 前置，并于 2026-07-13 批准通过 `qunce` v1.2 全域发布到 Hermes、WorkBuddy、Codex、Claude。

一句话：GPT 戴蓝帽做开题与裁决，同时建立前置红帽；Gemini 只戴白、黑、黄、绿四顶窄帽并按需出席；Claude 戴终审红帽检查用户适配并装包。

## 一分钟上手

前置：`codex`、`agy`、`claude` 三个 CLI 已登录，另有 Python 3。

```bash
bash bin/preflight.sh
```

交给 Hermes 总控：

```text
cd 脚手架 && hermes
读取 ./HERMES.md 并全程严格遵守。
群策：<问题原文>
```

## 六帽职责

| 帽子 | 家族 | 职责 | 默认模型 |
|---|---|---|---|
| 蓝帽 | GPT | gate、开题、任务分配、证据裁决 | gpt-5.6-terra / gpt-5.5 |
| 前置红帽 | GPT | 提取用户原话、历史偏好与适配假设 | 随 opener |
| 白帽 | Gemini | 事实、来源、日期、未知 | Gemini 3.1 Pro (High) |
| 黑帽 | Gemini | 反证、致命风险、失败条件 | Gemini 3.1 Pro (High) |
| 黄帽 | Gemini | 价值、收益与成立条件 | Gemini 3.1 Pro (High) |
| 绿帽 | Gemini | 替代路径、跳出伪二选一 | Gemini 3.1 Pro (High) |
| 终审红帽 | Claude | 用户适配审计与薄包装配 | claude-opus-4-8 |

Claude synth 默认有 300 秒墙钟上限，可用 `QC_CLAUDE_TIMEOUT_SECONDS` 调整。调用开始时会显示最长等待时间；命中上限或返回非零状态后，`call.sh` 自动终止 Claude 进程组、切换 `gpt-5.6-sol high`，并挂 `synth 降级` 雷，不再无期限静默等待。

失败证据保存在当前 run 的 `runtime/claude/`：`synth-r<轮次>.stdout.log`、`.stderr.log`、`.debug.log` 分别保留失败前的三路原始证据（每路最多保留末尾 64 KiB），`synth-r<轮次>.log` 是供 guard 和用户查看的聚合日志。成功调用会清理临时 debug/stderr，不生成失败聚合日志。上述 runtime 日志只属于本地 run，不得同步到 GitHub。

薄包只通报“Claude 调用失败并降级”，不擅自猜原因。只有 stderr / debug 诊断证据明确命中 `HTTP 529 + overloaded` 时才标为“Claude 服务端过载（HTTP 529）”；stdout 仅供审计，不参与分类。命中群策墙钟哨兵时标为“Claude 调用超时（超过配置上限）”；命中 `rate limit` / `quota`、`login` / `auth`、一般 `timeout` 时，active mine 才分别标为“疑似额度/频率限制”“疑似登录/认证问题”“疑似超时”，其他情况统一写“原因未分类”。

薄包正文采用柔性长度边界：900 字以内正常通过，901–1000 字提示后直接通过；超过 1000 字才要求定向压缩一次，二次仍超出则按既有 regression 出口保留交付。短而完整的结论不会为了接近 900 字被扩写。

## 调用纪律

- 四个 Gemini 帽子是固定职责，不是每题固定全开。
- 白帽若启用必须先执行；黑、黄、绿读取白帽证据后并行。
- GPT 蓝帽不按席位数量投票，只看证据成色、失败条件和用户适配。
- 普通完整题最多 8 次调用：gate 1、opener 1、Gemini 4、aggregate 1、synth 1；按需跳帽后会更少。
- 同一输出有运行锁时禁止重试；成功输出按输入指纹复用，不重复计数。

## 测试时保护 Claude 额度

静态回归完全不调用模型：

```bash
python3 -m unittest discover -s tests -v
bash bin/preflight.sh
```

需要端到端测试 synth 时，用 GPT 替代 Claude：

```bash
QC_TEST_SYNTH_WITH_GPT=1 bash bin/call.sh synth <run> 3 <输出> <上下文...>
```

只检查 Claude 是否能接收发布消息：

```bash
bash bin/preflight.sh --ping-claude
```

该检查只发送一句短消息并期待 `RECEIVED`，不传研究或综合上下文。

## 资源封顶

| 家族 | 单次运行默认上限 |
|---|---:|
| Gemini | 4 |
| GPT | 12 |
| Claude | 2 |

Gemini 的 4 是硬上限，不是调用目标；opener 标为 `skip` 的帽子不调用。

## 文件地图

```text
HERMES.md                 v0.3 总控流程
设计规格_v0.3_六帽职责.md  已批准设计
实施计划_v0.3_六帽职责.md  实施与验证步骤
bin/hat_plan.py            结构化解析四帽 run/skip
bin/call.sh                三通道路由、运行锁、原子输出、完成标记
bin/guard.py               家族预算、帽子缺席与降级状态
prompts/opener.md          GPT 蓝帽 + 前置红帽
prompts/hat_*.md           Gemini 四帽窄职责
prompts/aggregate.md       GPT 蓝帽裁决
prompts/synth.md           Claude 终审红帽 + 装包
tests/test_six_hats.py     v0.3 回归
```

## 兼容范围

- v0.2 的 framework、research、research_check 和 adversary 文件保留，只供旧 run 追溯；v0.3 主流程不调用。
- 旧 run 不迁移、不重写。
- 用户已于 2026-07-13 明确决定不做同题 A/B，并批准把 `qunce` v1.2 发布到 Hermes、WorkBuddy、Codex、Claude 四端；该授权只覆盖群策入口，不代表群力、整个 3 模型 7 Agent 候选或其他能力自动发布。
