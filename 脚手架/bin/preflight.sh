#!/usr/bin/env bash
# 群策 · 预检——在你的机器上一条命令验证全部依赖与管道，代替"交给总控修一轮"。
# 用法: bash bin/preflight.sh          # 静态检查 + 管道干跑（不调模型、不花钱）
#       bash bin/preflight.sh --ping         # 对三家 CLI 各发一次最小实调
#       bash bin/preflight.sh --ping-claude  # 只验证 Claude 能接收发布消息（最省额度）
# 兼容 macOS 自带 bash 3.2。
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="$HOME/.local/bin:$PATH"
PASS=0; FAIL=0
ok()  { echo "  ✅ $1"; PASS=$((PASS+1)); }
bad() { echo "  ❌ $1"; FAIL=$((FAIL+1)); }

echo "== 1. 运行环境 =="
if command -v python3 >/dev/null 2>&1; then ok "python3: $(python3 -V 2>&1)"; else bad "缺 python3"; fi
echo "  ℹ️  bash: ${BASH_VERSION:-未知}（脚本已做 3.2 兼容，无需升级）"

echo "== 2. 三家 CLI（与群力前置条件相同） =="
for c in codex agy claude; do
  if command -v "$c" >/dev/null 2>&1; then ok "$c → $(command -v "$c")"; else bad "缺 $c CLI（未安装或不在 PATH）"; fi
done

echo "== 3. 脚手架完整性 =="
for f in bin/call.sh bin/new_run.sh bin/guard.py bin/count.py bin/assemble.py bin/ledger.py bin/finalize.py bin/hat_plan.py bin/run_with_timeout.py \
         prompts/gate.md prompts/opener.md prompts/hat_white.md prompts/hat_black.md prompts/hat_yellow.md prompts/hat_green.md prompts/synth.md prompts/aggregate.md \
         HERMES.md CLAUDE.md ledgers/mines.json ledgers/defaults.json; do
  if [[ -f "$ROOT/$f" ]]; then ok "$f"; else bad "缺 $f"; fi
done
if bash -n "$ROOT/bin/call.sh" 2>/dev/null;    then ok "call.sh 语法";    else bad "call.sh 语法错误"; fi
if bash -n "$ROOT/bin/new_run.sh" 2>/dev/null; then ok "new_run.sh 语法"; else bad "new_run.sh 语法错误"; fi
for f in guard count assemble ledger hat_plan run_with_timeout; do
  if python3 -c "import ast;ast.parse(open('$ROOT/bin/$f.py').read())" 2>/dev/null; then ok "$f.py 语法"; else bad "$f.py 语法错误"; fi
done
for j in mines defaults; do
  if python3 -c "import json;json.load(open('$ROOT/ledgers/$j.json'))" 2>/dev/null; then ok "$j.json 可解析"; else bad "$j.json 损坏"; fi
done

echo "== 4. 管道干跑（在 /tmp 副本上，不调模型、不污染 runs/ 与台账） =="
TMP="$(mktemp -d)"
mkdir -p "$TMP/bx"
cp -R "$ROOT/bin" "$ROOT/prompts" "$ROOT/ledgers" "$TMP/bx/"
R="$(bash "$TMP/bx/bin/new_run.sh" "预检干跑" 2>/dev/null | tail -1)"
if [[ -n "$R" && -f "$TMP/bx/runs/$R/state.json" ]]; then ok "new_run（问题快照+状态初始化+开场自查雷单）"; else bad "new_run 失败"; fi
if python3 "$TMP/bx/bin/guard.py" precall "$R" gate >/dev/null 2>&1; then ok "guard precall"; else bad "guard precall"; fi
if python3 "$TMP/bx/bin/count.py" "$R" gate >/dev/null 2>&1; then ok "count 计数"; else bad "count 计数"; fi
cat > "$TMP/bx/runs/$R/opening.md" <<'EOF'
## 帽子调用计划
- 白帽: run — 预检事实
- 黑帽: run — 预检风险
- 黄帽: skip — 预检跳过
- 绿帽: skip — 预检跳过
EOF
if python3 "$TMP/bx/bin/hat_plan.py" validate "$TMP/bx/runs/$R/opening.md" >/dev/null 2>&1; then ok "hat_plan 四帽计划解析"; else bad "hat_plan 解析失败"; fi
cat > "$TMP/bx/runs/$R/synth_raw.md" <<'EOF'
# 附件
## 分歧图
- 干跑占位。
## 假设台账
- [bet] 干跑占位。
# 薄包
## 包头
- 原始问题: 预检干跑
- 发起时间: 2026-01-01 00:00
## 摘要
干跑。
## 决策单
### 题1: 占位
- 候选项: A / B
- 影响: A→一；B→二。
- 推荐默认: A
- 理由: 干跑。
EOF
if python3 "$TMP/bx/bin/assemble.py" "$R" "$TMP/bx/runs/$R/synth_raw.md" >/dev/null 2>&1; then
  ok "assemble 机检（拆分/四要素/禁词/长度）"
else
  bad "assemble 机检失败"
fi
rm -rf "$TMP"

if [[ "${1:-}" == "--ping-claude" ]]; then
  echo "== 5. Claude 最小发布消息连通检查 =="
  PING_CLA="${QC_SYNTH_MODEL:-claude-opus-4-8}"
  if OUT_CLA="$(claude -p --model "$PING_CLA" "群策 v0.3 发布消息连通测试。只回复：RECEIVED" 2>&1)"; then
    ok "claude ($PING_CLA): $(printf '%s' "$OUT_CLA" | tail -1 | cut -c1-40)"
  else
    bad "claude 连通失败: $(printf '%s' "$OUT_CLA" | tail -1 | cut -c1-80)"
  fi
elif [[ "${1:-}" == "--ping" ]]; then
  echo "== 5. 三通道最小实调（各一次，验证登录态与模型名字符串） =="
  PING_GPT="${QC_GATE_MODEL:-gpt-5.6-terra}"
  PING_GEM="${QC_HAT_MODEL:-Gemini 3.1 Pro (High)}"
  PING_CLA="${QC_SYNTH_MODEL:-claude-opus-4-8}"
  if OUT_GPT="$(codex exec --skip-git-repo-check -c model="$PING_GPT" -c model_reasoning_effort=minimal "只回复两个字母: OK" 2>&1)"; then
    ok "codex ($PING_GPT): $(printf '%s' "$OUT_GPT" | tail -1 | cut -c1-40)"
  else
    bad "codex 实调失败: $(printf '%s' "$OUT_GPT" | tail -1 | cut -c1-80)"
  fi
  if OUT_GEM="$(agy -p --model "$PING_GEM" "只回复两个字母: OK" 2>&1)"; then
    ok "agy ($PING_GEM): $(printf '%s' "$OUT_GEM" | tail -1 | cut -c1-40)"
  else
    bad "agy 实调失败（agy models 查可用模型名）: $(printf '%s' "$OUT_GEM" | tail -1 | cut -c1-80)"
  fi
  if OUT_CLA="$(claude -p --model "$PING_CLA" "只回复两个字母: OK" 2>&1)"; then
    ok "claude ($PING_CLA): $(printf '%s' "$OUT_CLA" | tail -1 | cut -c1-40)"
  else
    bad "claude 实调失败（可能需 claude /login）: $(printf '%s' "$OUT_CLA" | tail -1 | cut -c1-80)"
  fi
else
  echo "== 5. 跳过实调（加 --ping-claude 只测 Claude；加 --ping 测三通道） =="
fi

echo
echo "结果: ✅ $PASS 项通过，❌ $FAIL 项失败"
if [[ $FAIL -eq 0 ]]; then
  echo "预检通过：可直接交给 Hermes/Claude 总控跑。首单建议盯完整流程一次。"
else
  echo "先修 ❌ 项再上总控。"
  exit 1
fi
