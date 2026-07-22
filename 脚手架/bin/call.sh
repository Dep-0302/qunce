#!/usr/bin/env bash
# 群策 · 统一调用入口 v0.3（六帽路由 + 原子输出 + 幂等复用 + synth 降级）
# 用法: call.sh <seat> <run_id> <档位1-4> <输出文件> [上下文文件...]
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"

if [[ $# -lt 4 ]]; then
  echo "用法: call.sh <seat> <run_id> <档位1-4> <输出文件> [上下文文件...]" >&2
  exit 1
fi
SEAT=$1; RUN=$2; LEVEL=$3; OUT=$4; shift 4
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUN_DIR="$ROOT/runs/$RUN"

QC_GATE_MODEL="${QC_GATE_MODEL:-gpt-5.6-terra}"
QC_OPENER_MODEL="${QC_OPENER_MODEL:-gpt-5.5}"
QC_HAT_MODEL="${QC_HAT_MODEL:-${QC_RESEARCH_MODEL:-Gemini 3.1 Pro (High)}}"
QC_RESEARCH_MODEL="${QC_RESEARCH_MODEL:-Gemini 3.1 Pro (High)}"
QC_RESEARCH_CHECK_MODEL="${QC_RESEARCH_CHECK_MODEL:-gpt-5.6-terra}"
QC_FRAMEWORK_MODEL="${QC_FRAMEWORK_MODEL:-Gemini 3.1 Pro (High)}"
QC_ADV_GPT_MODEL="${QC_ADV_GPT_MODEL:-gpt-5.6-sol}"
QC_ADV_GEMINI_MODEL="${QC_ADV_GEMINI_MODEL:-Gemini 3.1 Pro (High)}"
QC_AGGREGATE_MODEL="${QC_AGGREGATE_MODEL:-gpt-5.6-terra}"
QC_SYNTH_MODEL="${QC_SYNTH_MODEL:-claude-opus-4-8}"
QC_SYNTH_FALLBACK_MODEL="${QC_SYNTH_FALLBACK_MODEL:-gpt-5.6-sol}"
QC_CLAUDE_TIMEOUT_SECONDS="${QC_CLAUDE_TIMEOUT_SECONDS:-300}"
QC_TEST_SYNTH_WITH_GPT="${QC_TEST_SYNTH_WITH_GPT:-0}"
QC_ROUND="${QC_ROUND:-1}"
QC_VIEW="${QC_VIEW:-}"
AGY_PRINT_TIMEOUT="${AGY_PRINT_TIMEOUT:-5m}"
QC_RUNTIME_DIR="${QC_RUNTIME_DIR:-$RUN_DIR/runtime}"

case "$SEAT" in
  adv_gpt|adv_gemini) PROMPT_FILE="$ROOT/prompts/adversary.md" ;;
  gate|opener|research|research_check|framework_critique|aggregate|synth|hat_white|hat_black|hat_yellow|hat_green)
    PROMPT_FILE="$ROOT/prompts/${SEAT}.md" ;;
  *) echo "未知 seat: $SEAT" >&2; exit 1 ;;
esac
[[ -f "$PROMPT_FILE" ]] || { echo "缺席位 prompt: $PROMPT_FILE" >&2; exit 1; }
[[ -f "$RUN_DIR/question.md" ]] || { echo "run 不存在，先 bin/new_run.sh: $RUN" >&2; exit 1; }

INPUT="$(cat "$PROMPT_FILE")

===== 本次调用 =====
run_id: ${RUN}
seat: ${SEAT}
round: ${QC_ROUND}
test_synth_with_gpt: ${QC_TEST_SYNTH_WITH_GPT}
（严格按上方席位规范的输出格式作答，只输出正文，不要寒暄）

===== 问题快照 =====
$(cat "$RUN_DIR/question.md")
"

if [[ -n "$QC_VIEW" ]]; then
  INPUT+="
===== 本次职责锚点 =====
${QC_VIEW}
"
fi

if [[ $# -gt 0 ]]; then
  for CTX in "$@"; do
    [[ -f "$CTX" ]] || { echo "[qc-call] 上下文文件不存在: $CTX" >&2; exit 1; }
    INPUT+="
===== 上下文: $(basename "$CTX") =====
$(cat "$CTX")
"
  done
fi

if [[ "$SEAT" == "synth" && -f "$RUN_DIR/active_mines.md" ]]; then
  INPUT+="
===== 开场雷单摘要（自动注入）=====
$(cat "$RUN_DIR/active_mines.md")
"
fi

if [[ "$SEAT" == "synth" ]]; then
  DEG=$(python3 -c "import json;print(json.load(open('$RUN_DIR/state.json')).get('claude_degraded',False))" 2>/dev/null || echo False)
  if [[ "$DEG" == "True" ]]; then
    INPUT+="
===== synth 降级通知（必须落进正文）=====
本次终审红帽因 Claude 不可用，改用 GPT（gpt-5.6-sol high）。薄包正文必须出现「synth 降级」雷。
"
  fi
  HAT_GAP=$(python3 -c "import json;print(json.load(open('$RUN_DIR/state.json')).get('mine_flags',{}).get('needs_hat_gap_mine',False))" 2>/dev/null || echo False)
  if [[ "$HAT_GAP" == "True" ]]; then
    INPUT+="
===== 帽子缺席通知（必须落进正文）=====
计划启用的 Gemini 帽子存在缺席。薄包正文必须出现「帽子缺席」雷，并说明结论覆盖面受限。
"
  fi
  FW_UNRESOLVED=$(python3 -c "import json;print(json.load(open('$RUN_DIR/state.json')).get('mine_flags',{}).get('needs_framework_unresolved_mine',False))" 2>/dev/null || echo False)
  if [[ "$FW_UNRESOLVED" == "True" ]]; then
    INPUT+="
===== 旧版框架风险未收敛通知（必须落进正文）=====
该旧 run 带有未收敛框架风险。薄包正文必须出现「框架风险未收敛」。
"
  fi
fi

case "$LEVEL" in
  1) EFFORT=low;    THINK_HINT="" ;;
  2) EFFORT=low;    THINK_HINT=$'\n\nthink' ;;
  3) EFFORT=medium; THINK_HINT=$'\n\nthink hard' ;;
  4) EFFORT=high;   THINK_HINT=$'\n\nultrathink' ;;
  *) echo "档位须为1-4" >&2; exit 1 ;;
esac

mkdir -p "$(dirname "$OUT")"
INPUT_SHA256=$(printf '%s' "$INPUT" | shasum -a 256 | awk '{print $1}')
DONE_FILE="${OUT}.done"
LOCK_DIR="${OUT}.lockdir"

if [[ -s "$OUT" && -f "$DONE_FILE" ]] && \
   grep -q "^seat=${SEAT}$" "$DONE_FILE" && \
   grep -q "^input_sha256=${INPUT_SHA256}$" "$DONE_FILE"; then
  echo "[qc-call] 复用已完成：$SEAT → $OUT"
  exit 0
fi

acquire_lock() {
  if mkdir "$LOCK_DIR" 2>/dev/null; then
    printf '%s\n' "$$" > "$LOCK_DIR/pid"
    return 0
  fi
  local holder=""
  [[ -f "$LOCK_DIR/pid" ]] && holder=$(cat "$LOCK_DIR/pid" 2>/dev/null || true)
  if [[ -n "$holder" ]] && kill -0 "$holder" 2>/dev/null; then
    echo "[qc-call] 仍在运行，禁止重复调用: $SEAT → $OUT (pid=$holder)" >&2
    return 4
  fi
  rm -rf "$LOCK_DIR"
  mkdir "$LOCK_DIR"
  printf '%s\n' "$$" > "$LOCK_DIR/pid"
}

acquire_lock || exit $?
TMP_OUT="${OUT}.tmp.$$"
cleanup() {
  rm -f "$TMP_OUT"
  rm -rf "$LOCK_DIR"
}
trap cleanup EXIT INT TERM

python3 "$ROOT/bin/guard.py" precall "$RUN" "$SEAT"

if [[ "$SEAT" == "synth" ]]; then
  DEGRADED=$(python3 -c "import json;print(json.load(open('$RUN_DIR/state.json')).get('claude_degraded',False))" 2>/dev/null || echo False)
  if [[ "$QC_TEST_SYNTH_WITH_GPT" == "1" ]]; then
    echo "[qc-call] 测试模式：synth 使用 GPT（$QC_SYNTH_FALLBACK_MODEL high），不消耗 Claude" >&2
    codex exec --skip-git-repo-check --ephemeral -c model="$QC_SYNTH_FALLBACK_MODEL" -c model_reasoning_effort=high "$INPUT" > "$TMP_OUT"
  elif [[ "$DEGRADED" == "True" ]]; then
    echo "[qc-call] synth 降级：走 GPT（$QC_SYNTH_FALLBACK_MODEL high）" >&2
    codex exec --skip-git-repo-check --ephemeral -c model="$QC_SYNTH_FALLBACK_MODEL" -c model_reasoning_effort=high "$INPUT" > "$TMP_OUT"
  else
    WS="$RUN_DIR/claude_ws"; mkdir -p "$WS"
    CLAUDE_LOG_DIR="$RUN_DIR/runtime/claude"
    CLAUDE_LOG_FILE="$CLAUDE_LOG_DIR/synth-r${QC_ROUND}.log"
    CLAUDE_LOG_REL="runtime/claude/synth-r${QC_ROUND}.log"
    CLAUDE_STDOUT_FILE="$CLAUDE_LOG_DIR/synth-r${QC_ROUND}.stdout.log"
    CLAUDE_STDERR_FILE="$CLAUDE_LOG_DIR/synth-r${QC_ROUND}.stderr.log"
    CLAUDE_DEBUG_FILE="$CLAUDE_LOG_DIR/synth-r${QC_ROUND}.debug.log"
    mkdir -p "$CLAUDE_LOG_DIR"
    chmod 700 "$CLAUDE_LOG_DIR"
    case "$QC_CLAUDE_TIMEOUT_SECONDS" in
      ''|*[!0-9]*) echo "[qc-call] QC_CLAUDE_TIMEOUT_SECONDS 必须为正整数" >&2; exit 1 ;;
    esac
    if [[ "$QC_CLAUDE_TIMEOUT_SECONDS" -lt 1 ]]; then
      echo "[qc-call] QC_CLAUDE_TIMEOUT_SECONDS 必须大于 0" >&2
      exit 1
    fi
    rm -f "$CLAUDE_LOG_FILE" "$CLAUDE_STDOUT_FILE" "$CLAUDE_STDERR_FILE" "$CLAUDE_DEBUG_FILE"
    echo "[qc-call] Claude synth 开始（${QC_SYNTH_MODEL}；最长 ${QC_CLAUDE_TIMEOUT_SECONDS} 秒，失败自动切 GPT）" >&2
    if python3 "$ROOT/bin/run_with_timeout.py" \
      --timeout-seconds "$QC_CLAUDE_TIMEOUT_SECONDS" \
      --stdout "$TMP_OUT" \
      --stderr "$CLAUDE_STDERR_FILE" \
      --cwd "$WS" \
      -- claude -p --model "$QC_SYNTH_MODEL" --debug-file "$CLAUDE_DEBUG_FILE" "${INPUT}${THINK_HINT}"; then
      rm -f "$CLAUDE_STDERR_FILE" "$CLAUDE_DEBUG_FILE"
    else
      CLAUDE_STATUS=$?
      cp "$TMP_OUT" "$CLAUDE_STDOUT_FILE"
      for RAW_LOG in "$CLAUDE_STDOUT_FILE" "$CLAUDE_STDERR_FILE" "$CLAUDE_DEBUG_FILE"; do
        if [[ -f "$RAW_LOG" ]] && [[ $(wc -c < "$RAW_LOG") -gt 65536 ]]; then
          RAW_TAIL="${RAW_LOG}.tail.$$"
          {
            echo "[truncated: only the final 65536 bytes are retained]"
            tail -c 65536 "$RAW_LOG"
          } > "$RAW_TAIL"
          mv "$RAW_TAIL" "$RAW_LOG"
        fi
        [[ -f "$RAW_LOG" ]] && chmod 600 "$RAW_LOG"
      done
      {
        echo "# Claude synth failure evidence"
        echo "exit_status: $CLAUDE_STATUS"
        echo "wall_clock_limit_seconds: $QC_CLAUDE_TIMEOUT_SECONDS"
        for SECTION in stderr debug stdout-evidence-only; do
          case "$SECTION" in
            stderr) SECTION_FILE="$CLAUDE_STDERR_FILE" ;;
            debug) SECTION_FILE="$CLAUDE_DEBUG_FILE" ;;
            stdout-evidence-only) SECTION_FILE="$CLAUDE_STDOUT_FILE" ;;
          esac
          echo
          echo "## $SECTION"
          if [[ -s "$SECTION_FILE" ]]; then cat "$SECTION_FILE"; else echo "[empty]"; fi
        done
      } > "$CLAUDE_LOG_FILE"
      chmod 600 "$CLAUDE_LOG_FILE"
      if grep -q '^QC_WRAPPER_SIGNAL=' "$CLAUDE_STDERR_FILE"; then
        echo "[qc-call] Claude synth 被外部取消；已清理进程组，不启动 GPT 兜底。证据: $CLAUDE_LOG_REL" >&2
        exit "$CLAUDE_STATUS"
      fi
      echo "[qc-call] Claude 调用失败，标记降级并切 GPT" >&2
      python3 "$ROOT/bin/guard.py" claude-failed "$RUN" "$CLAUDE_LOG_FILE"
      INPUT+="
===== synth 降级通知（必须落进正文）=====
本次 Claude synth 调用失败，改用 GPT（gpt-5.6-sol high）按同一契约收口。薄包正文必须写明「Claude 调用失败并降级」，原因见 ${CLAUDE_LOG_REL}；不得擅自判断额度、认证、网络或其他具体原因。
"
      codex exec --skip-git-repo-check --ephemeral -c model="$QC_SYNTH_FALLBACK_MODEL" -c model_reasoning_effort=high "$INPUT" > "$TMP_OUT"
    fi
  fi
else
  AGY_LOG_DIR="$QC_RUNTIME_DIR/agy"
  mkdir -p "$AGY_LOG_DIR"
  AGY_LOG_FILE="$AGY_LOG_DIR/${SEAT}-r${QC_ROUND}-$$.log"
  case "$SEAT" in
    gate)       codex exec --skip-git-repo-check --ephemeral -c model="$QC_GATE_MODEL" -c model_reasoning_effort="$EFFORT" "$INPUT" > "$TMP_OUT" ;;
    opener)     codex exec --skip-git-repo-check --ephemeral -c model="$QC_OPENER_MODEL" -c model_reasoning_effort="$EFFORT" "$INPUT" > "$TMP_OUT" ;;
    aggregate)  codex exec --skip-git-repo-check --ephemeral -c model="$QC_AGGREGATE_MODEL" -c model_reasoning_effort="$EFFORT" "$INPUT" > "$TMP_OUT" ;;
    research_check) codex exec --skip-git-repo-check --ephemeral -c model="$QC_RESEARCH_CHECK_MODEL" -c model_reasoning_effort="$EFFORT" "$INPUT" > "$TMP_OUT" ;;
    adv_gpt)    codex exec --skip-git-repo-check --ephemeral -c model="$QC_ADV_GPT_MODEL" -c model_reasoning_effort="$EFFORT" "$INPUT" > "$TMP_OUT" ;;
    hat_white|hat_black|hat_yellow|hat_green)
      agy --model "$QC_HAT_MODEL" --print-timeout "$AGY_PRINT_TIMEOUT" --log-file "$AGY_LOG_FILE" -p "$INPUT" > "$TMP_OUT" ;;
    research)
      agy --model "$QC_RESEARCH_MODEL" --print-timeout "$AGY_PRINT_TIMEOUT" --log-file "$AGY_LOG_FILE" -p "$INPUT" > "$TMP_OUT" ;;
    framework_critique)
      agy --model "$QC_FRAMEWORK_MODEL" --print-timeout "$AGY_PRINT_TIMEOUT" --log-file "$AGY_LOG_FILE" -p "$INPUT" > "$TMP_OUT" ;;
    adv_gemini)
      agy --model "$QC_ADV_GEMINI_MODEL" --print-timeout "$AGY_PRINT_TIMEOUT" --log-file "$AGY_LOG_FILE" -p "$INPUT" > "$TMP_OUT" ;;
    *) echo "未处理的 seat: $SEAT" >&2; exit 1 ;;
  esac
fi

validate_output() {
  local out="$1" expected=""
  [[ -f "$out" ]] || return 2
  local content; content=$(cat "$out")
  if [[ ${#content} -lt 50 ]]; then
    echo "[qc-validate] 产出过短(<50字符): $SEAT" >&2; return 2
  fi
  if echo "$content" | grep -qi "I am running on"; then
    echo "[qc-validate] 含 agy 身份横幅: $SEAT" >&2; return 2
  fi
  case "$SEAT" in
    gate) grep -q "verdict:" "$out" || { echo "[qc-validate] gate 缺 verdict" >&2; return 2; } ;;
    opener) python3 "$ROOT/bin/hat_plan.py" validate "$out" >/dev/null || return 2 ;;
    hat_white) expected="## 白帽证据卡" ;;
    hat_black) expected="## 黑帽反证卡" ;;
    hat_yellow) expected="## 黄帽价值卡" ;;
    hat_green) expected="## 绿帽替代卡" ;;
    aggregate) expected="## 蓝帽裁决稿" ;;
    synth)
      grep -q "^# 薄包" "$out" && grep -q "^# 附件" "$out" || { echo "[qc-validate] synth 缺薄包/附件" >&2; return 2; }
      ;;
  esac
  if [[ -n "$expected" ]] && ! grep -q "^${expected}$" "$out"; then
    echo "[qc-validate] $SEAT 缺输出头: $expected" >&2; return 2
  fi
  if [[ "$SEAT" == "hat_white" ]] && ! awk '
    /\[verified-fact\]/ && ($0 !~ /\[source:/ || $0 !~ /\[date:/) { bad=1 }
    END { exit bad }
  ' "$out"; then
    echo "[qc-validate] 白帽 verified-fact 缺 source/date" >&2; return 2
  fi
  return 0
}

if ! validate_output "$TMP_OUT"; then
  echo "[qc-call] $SEAT 产出校验未通过，未计入预算" >&2
  exit 2
fi

mv "$TMP_OUT" "$OUT"
if [[ "$SEAT" == "synth" && "$QC_TEST_SYNTH_WITH_GPT" == "1" ]]; then
  QC_SYNTH_USED_GPT=1 python3 "$ROOT/bin/count.py" "$RUN" "$SEAT"
else
  python3 "$ROOT/bin/count.py" "$RUN" "$SEAT"
fi
DONE_TMP="${DONE_FILE}.tmp.$$"
{
  printf 'seat=%s\n' "$SEAT"
  printf 'input_sha256=%s\n' "$INPUT_SHA256"
} > "$DONE_TMP"
mv "$DONE_TMP" "$DONE_FILE"
echo "[qc-call] $SEAT run=$RUN L$LEVEL → $OUT"
