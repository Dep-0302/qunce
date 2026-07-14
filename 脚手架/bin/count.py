#!/usr/bin/env python3
"""群策 · 调用计数 v0.3（家族分桶 + flock 并发安全 + synth 降级记 gpt）。
用法: count.py <run_id> <seat>
并行安全：多子代理并行调用时，flock 排他锁防 state.json 读写竞争。
synth 降级走 GPT 通道时按实际家族计 gpt（§4.7，修 v0.2 记错家族 bug）。"""
import json, os, sys, time, fcntl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEAT_FAMILY = [
    ("gate", "gpt"), ("opener", "gpt"), ("research_check", "gpt"),
    ("adv_gpt", "gpt"), ("aggregate", "gpt"),
    ("hat_white", "gemini"), ("hat_black", "gemini"),
    ("hat_yellow", "gemini"), ("hat_green", "gemini"),
    ("research", "gemini"), ("framework_critique", "gemini"), ("adv_gemini", "gemini"),
    ("synth", "claude"),
]


def family_of(seat):
    for key, fam in SEAT_FAMILY:
        if seat.startswith(key):
            return fam
    return "gpt"


run, seat = sys.argv[1], sys.argv[2]
p = os.path.join(ROOT, "runs", run, "state.json")
lockp = p + ".lock"
with open(lockp, "w") as lf:
    fcntl.flock(lf, fcntl.LOCK_EX)
    try:
        with open(p, encoding="utf-8") as f:
            st = json.load(f)
        fam = family_of(seat)
        # synth 降级走 GPT 通道时，按实际家族计 gpt（§4.7）
        if seat.startswith("synth") and (st.get("claude_degraded") or os.environ.get("QC_SYNTH_USED_GPT") == "1"):
            fam = "gpt"
        st.setdefault("calls", {"gemini": 0, "gpt": 0, "claude": 0})
        st["calls"][fam] = st["calls"].get(fam, 0) + 1
        st.setdefault("log", []).append(
            {"t": time.strftime("%Y-%m-%d %H:%M:%S"), "seat": seat, "fam": fam, "n": st["calls"][fam]})
        with open(p, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=2)
        print(f"[qc-count] {seat}({fam}) 第 {st['calls'][fam]} 次 "
              f"[G:{st['calls']['gemini']}/P:{st['calls']['gpt']}/C:{st['calls']['claude']}]")
    finally:
        fcntl.flock(lf, fcntl.LOCK_UN)
