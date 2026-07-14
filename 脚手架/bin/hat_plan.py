#!/usr/bin/env python3
"""解析 opener 的四帽调用计划。只用标准库，避免脆弱 grep。"""

import re
import sys
from pathlib import Path


HATS = {"白帽": "white", "黑帽": "black", "黄帽": "yellow", "绿帽": "green"}
LINE = re.compile(r"^\s*-\s*(白帽|黑帽|黄帽|绿帽)\s*:\s*([^\s—-]+)\s*(?:—|-)\s*(.+?)\s*$")


def parse_plan(path):
    text = Path(path).read_text(encoding="utf-8")
    plan = {}
    for raw in text.splitlines():
        if not re.match(r"^\s*-\s*(白帽|黑帽|黄帽|绿帽)\s*:", raw):
            continue
        match = LINE.match(raw)
        if not match:
            raise ValueError(f"帽子计划格式错误: {raw.strip()}")
        cn_name, status, _reason = match.groups()
        if status not in ("run", "skip"):
            raise ValueError(f"非法状态: {cn_name}={status}，只允许 run|skip")
        key = HATS[cn_name]
        if key in plan:
            raise ValueError(f"帽子重复: {cn_name}")
        plan[key] = status
    missing = [cn for cn, key in HATS.items() if key not in plan]
    if missing:
        raise ValueError(f"缺少帽子: {', '.join(missing)}")
    if not any(status == "run" for status in plan.values()):
        raise ValueError("至少启用一顶 Gemini 帽子")
    return plan


def main(argv):
    if len(argv) != 3 or argv[1] not in ("validate", "enabled"):
        print("用法: hat_plan.py validate|enabled <opening.md>", file=sys.stderr)
        return 1
    try:
        plan = parse_plan(argv[2])
    except (OSError, ValueError) as exc:
        print(f"[hat-plan] {exc}", file=sys.stderr)
        return 2
    if argv[1] == "validate":
        print("[hat-plan] valid " + " ".join(f"{k}={v}" for k, v in plan.items()))
    else:
        print(" ".join(key for key, status in plan.items() if status == "run"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
