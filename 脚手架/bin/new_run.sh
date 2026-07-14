#!/usr/bin/env bash
# 开一次群策运行：快照问题 + 初始化状态 + 开场自查活跃雷（协议 §5.1 包头 / §6 雷看护）
# 用法: new_run.sh "<粗糙问题文本>"   或   new_run.sh -f <问题文件>
# 输出: run_id（最后一行，供总控捕获）
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

if [[ "${1:-}" == "-f" ]]; then Q="$(cat "$2")"; else Q="${1:?用法: new_run.sh \"<问题>\" 或 -f <文件>}"; fi

RUN="$(date +%Y%m%d_%H%M%S)"
RUN_DIR="$ROOT/runs/$RUN"
mkdir -p "$RUN_DIR"/{research,adv,attachments}

{
  echo "# 原始问题快照"
  echo
  echo "- 发起时间: $(date '+%Y-%m-%d %H:%M')"
  echo
  printf '%s\n' "$Q"   # printf 而非 echo：问题文本含反斜杠/-n 开头时不被吞
} > "$RUN_DIR/question.md"

python3 "$ROOT/bin/guard.py" init "$RUN"
python3 "$ROOT/bin/guard.py" mines-check > "$RUN_DIR/active_mines.md"

echo "$RUN"
