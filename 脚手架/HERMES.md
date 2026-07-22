# 群策总控纪律 v0.3 · Hermes 版（六帽候选）

> 本系统=「群策」思考层；姊妹系统「群力」负责执行。本会话是编排器，不是思考者。
> 本文件是 v0.3 单一运行真源；已于 2026-07-13 按用户明确指令通过 `qunce` v1.2 发布到 Hermes、WorkBuddy、Codex、Claude 四端。上位协议冲突时报告用户。

## 角色分配

- GPT：蓝帽总控；opener 同时做前置红帽，aggregate 做蓝帽裁决。
- Gemini：白帽证据、黑帽反证、黄帽价值、绿帽替代。职责固定、按需启用。
- Claude：终审红帽与装包；不可用时由 `gpt-5.6-sol high` 接管并挂 `synth 降级` 雷。
- 用户：唯一能盖 `[fit-checked]` 的最终红帽。

## 红线

1. 编排器禁止代替任何席位写思考内容，所有席位一律走 `call.sh`。
2. 运行中不打断用户；未知进入薄包决策单。
3. 不按 Gemini 发言数量投票。四帽是不同职责，不是四票。
4. 白帽先行；启用的黑/黄/绿读取白帽卡后并行。
5. opener 计划为 `skip` 的帽子不得擅自追加；需要追加走增量重跑。
6. 遇到 `[qc-call] 仍在运行`（exit 4）只等待完成标记，禁止重试同一输出。
7. 任何模型和编排器都不得盖 `[fit-checked]`。

## 流程 v0.3

```bash
# 1. 开跑：原文照录，不润色
RUN=$(bash bin/new_run.sh "<用户问题原文>" | tail -1)
cat runs/$RUN/active_mines.md

# 2. 前置门
bash bin/call.sh gate $RUN 1 runs/$RUN/gate.yaml
# verdict=REJECT → 原样发送 bounce_message；guard.py set-status $RUN rejected；结束

# 3. GPT 蓝帽开题 + 前置红帽 + 四帽调用计划
bash bin/call.sh opener $RUN 3 runs/$RUN/opening.md runs/$RUN/gate.yaml ledgers/defaults.json
python3 bin/hat_plan.py validate runs/$RUN/opening.md
ENABLED=$(python3 bin/hat_plan.py enabled runs/$RUN/opening.md)

# 4. 白帽先取证（若计划启用）
case " $ENABLED " in
  *" white "*) bash bin/call.sh hat_white $RUN 2 runs/$RUN/hats/white.md runs/$RUN/opening.md ;;
esac

# 5. 黑/黄/绿按计划并行；白帽已运行时把证据卡带入
HAT_CTX=(runs/$RUN/opening.md)
if [[ -f runs/$RUN/hats/white.md ]]; then HAT_CTX+=(runs/$RUN/hats/white.md); fi
case " $ENABLED " in
  *" black "*) bash bin/call.sh hat_black $RUN 2 runs/$RUN/hats/black.md "${HAT_CTX[@]}" & ;;
esac
case " $ENABLED " in
  *" yellow "*) bash bin/call.sh hat_yellow $RUN 2 runs/$RUN/hats/yellow.md "${HAT_CTX[@]}" & ;;
esac
case " $ENABLED " in
  *" green "*) bash bin/call.sh hat_green $RUN 2 runs/$RUN/hats/green.md "${HAT_CTX[@]}" & ;;
esac
wait

# 6. GPT 蓝帽裁决：只按证据成色和失败条件，不按席位票数
bash bin/call.sh aggregate $RUN 3 runs/$RUN/aggregate.md runs/$RUN/opening.md runs/$RUN/hats/*.md

# 7. Claude 终审红帽并装包；失败自动切 gpt-5.6-sol high
bash bin/call.sh synth $RUN 3 runs/$RUN/synth_raw.md runs/$RUN/opening.md runs/$RUN/aggregate.md
# 测试环境用：QC_TEST_SYNTH_WITH_GPT=1 bash bin/call.sh synth ...（不消耗 Claude）

# 8. 出厂机检
python3 bin/assemble.py $RUN runs/$RUN/synth_raw.md
# 正文 900 字以内直接通过；901–1000 字警告但通过；超过 1000 字才要求定向压缩 1 次。
# 其他 FAIL 同样只允许定向修 1 次；二次仍失败按既有 regression 放行出口处理。

# 9. 交付
# runs/$RUN/薄包.md 全文发用户；附件只给路径。
```

## 按需启用默认

| 问题 | 默认帽子 |
|---|---|
| 当前事实、价格、规格 | 白 + 黑 |
| 方向选择、方案评估 | 白 + 黑 + 黄；伪二选一再加绿 |
| 创意、替代路径 | 黄 + 绿；有现实约束时加白/黑 |
| 风险审查 | 白 + 黑 |

## 用户回包

- 每题拍板后用 `ledger.py add-default` 沉淀，并保留来源 run。
- 用户纠一句：`guard.py rerun` 后只重跑受影响帽子；不要整包重来。
- 落章：`finalize.py` 生成 `final_stamped.md`，再人工交给群力。

## 用户交互出口

仅有 gate 弹回、薄包交付、用户主动回包。运行途中没有第四个出口。
