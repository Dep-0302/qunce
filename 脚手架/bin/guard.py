#!/usr/bin/env python3
"""群策 · 资源封顶与角色检查 v0.3（家族分桶 / 六帽缺席雷 / synth 降级 / flock 并发安全）。
v0.2.2 框架风险接口保留给旧 run；v0.3 主流程改用白黑黄绿四帽。
用法:
  guard.py init <run_id>
  guard.py precall <run_id> <seat>       # call.sh 前自动执行；违规 exit 3
  guard.py rerun <run_id>
  guard.py set-status <run_id> <rejected|parked>
  guard.py framework-unresolved <run_id> <framework_critique文件>
  guard.py mines-check
  guard.py claude-failed <run_id> [failure_log] # synth(Claude) 失败时调；标记降级+挂雷
"""
import json, os, sys, time, glob, subprocess, fcntl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_WALL_MIN = int(os.environ.get("QC_MAX_WALL_MIN", 45))
MAX_RERUNS = int(os.environ.get("QC_MAX_RERUNS", 2))
MAX_ACTIVE_MINES = int(os.environ.get("QC_MAX_ACTIVE_MINES", 12))
GEMINI_BUDGET = int(os.environ.get("QC_GEMINI_BUDGET", 4))
GPT_BUDGET = int(os.environ.get("QC_GPT_BUDGET", 12))            # v0.2.1: 8→12
CLAUDE_BUDGET = int(os.environ.get("QC_CLAUDE_BUDGET", 2))
RERUN_EXTRA = {"gemini": int(os.environ.get("QC_RERUN_EXTRA_GEMINI", 6)),
               "gpt": int(os.environ.get("QC_RERUN_EXTRA_GPT", 4)),
               "claude": int(os.environ.get("QC_RERUN_EXTRA_CLAUDE", 1))}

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
    return None


def state_path(run):
    return os.path.join(ROOT, "runs", run, "state.json")


def load(run):
    with open(state_path(run), encoding="utf-8") as f:
        return json.load(f)


def save(run, st):
    with open(state_path(run), "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=2)


def init(run):
    st = {
        "run_id": run, "pipeline_version": "v0.3", "started_at": time.time(),
        "calls": {"gemini": 0, "gpt": 0, "claude": 0},
        "budgets": {"gemini": GEMINI_BUDGET, "gpt": GPT_BUDGET, "claude": CLAUDE_BUDGET},
        "reruns_used": 0, "status": "running",
        "claude_degraded": False,
        "mine_flags": {
            "needs_over_budget_mine": False,
            "needs_same_source_mine": False,
            "needs_framework_mine": False,
            "needs_framework_unresolved_mine": False,
            "needs_fact_mine": False,
            "needs_gemini_starved_mine": False,
            "needs_degraded_mine": False,
            "needs_hat_gap_mine": False,
        },
        "missing_hats": [], "assemble_fails": 0, "log": [],
    }
    save(run, st)
    print(f"[qc-guard] run {run} 初始化。家族分桶：Gemini {GEMINI_BUDGET}/GPT {GPT_BUDGET}/Claude {CLAUDE_BUDGET}；墙钟 {MAX_WALL_MIN}min")


def adv_families(run):
    fams = set()
    for p in glob.glob(os.path.join(ROOT, "runs", run, "adv", "*.md")):
        n = os.path.basename(p)
        for fam in ("claude", "gpt", "gemini"):
            if fam in n:
                fams.add(fam)
    return fams


def add_mine(run, desc, trigger, rollback):
    try:
        subprocess.run(["python3", os.path.join(ROOT, "bin", "ledger.py"),
                        "add-mine", run, desc, trigger, rollback],
                       check=True, capture_output=True, timeout=5)
    except Exception:
        pass


def check_hetero(run, st):
    rd = os.path.join(ROOT, "runs", run)
    has_fw = os.path.exists(os.path.join(rd, "framework_critique.md"))
    has_fc = os.path.exists(os.path.join(rd, "research_check.md"))
    adv_fams = adv_families(run)
    f = st["mine_flags"]
    f["needs_framework_mine"] = not has_fw
    f["needs_fact_mine"] = not has_fc
    f["needs_same_source_mine"] = len(adv_fams) < 2
    if not has_fw:
        print("[§4.5 框架层] 无框架批判席产出 → 薄包挂「框架未经异源检验」雷")
    if not has_fc:
        print("[§4.5 事实层] 无事实抽检席产出 → 薄包挂「事实层未经异源检验」雷")
    if len(adv_fams) == 0:
        print("[§4.5 对抗层] 无对抗席产出 → 薄包挂「未经对抗」雷")
    elif len(adv_fams) < 2:
        print(f"[§4.5 对抗层] 全同源 {sorted(adv_fams)} → 薄包挂「同源对抗」雷，分歧图标「未经异源检验」")


HAT_NAMES = {"白帽": "white", "黑帽": "black", "黄帽": "yellow", "绿帽": "green"}


def _planned_hats(opening_path):
    """读取 opener 的结构化帽子计划；格式不合法视为全部缺席。"""
    import re
    if not os.path.exists(opening_path):
        return {}, ["opening"]
    with open(opening_path, encoding="utf-8") as opening_file:
        text = opening_file.read()
    plan = {}
    for raw in text.splitlines():
        match = re.match(r"^\s*-\s*(白帽|黑帽|黄帽|绿帽)\s*:\s*(run|skip)\s*(?:—|-)\s*.+$", raw)
        if match:
            plan[HAT_NAMES[match.group(1)]] = match.group(2)
    missing_plan = [key for key in HAT_NAMES.values() if key not in plan]
    return plan, missing_plan


def check_roles(run, st):
    """v0.3：核对计划为 run 的帽子是否以正式文件 + done 标记完成。"""
    rd = os.path.join(ROOT, "runs", run)
    plan, plan_errors = _planned_hats(os.path.join(rd, "opening.md"))
    missing = list(plan_errors)
    for hat, status in plan.items():
        if status != "run":
            continue
        out = os.path.join(rd, "hats", f"{hat}.md")
        if not (os.path.isfile(out) and os.path.getsize(out) > 0 and os.path.isfile(out + ".done")):
            missing.append(hat)
    flag_was_set = st.setdefault("mine_flags", {}).get("needs_hat_gap_mine", False)
    st["missing_hats"] = missing
    st["mine_flags"]["needs_hat_gap_mine"] = bool(missing)
    save(run, st)
    if missing:
        print(f"[六帽检查] 计划席位缺失: {', '.join(missing)} → 薄包挂「帽子缺席」雷")
        if not flag_was_set:
            add_mine(run, f"六帽计划存在缺席：{', '.join(missing)}",
                     "计划为 run 的帽子无正式输出或完成标记",
                     "只重跑缺席帽子；不要重复已完成席位")
    else:
        print("[六帽检查] 计划启用的帽子全部完成。")


def _precall_body(run, seat):
    st = load(run)
    if st["status"] == "delivered":
        print("[红线] 本次运行已交付。用户纠一句 → 先 guard.py rerun，再增量调用。")
        sys.exit(3)
    if st["status"] == "rejected":
        print("[红线] 本次运行已被前置门弹回，不得续跑。新问题请开新 run。")
        sys.exit(3)
    fam = family_of(seat)
    wall_min = (time.time() - st["started_at"]) / 60
    wall_over = wall_min > MAX_WALL_MIN
    bucket_over = []
    if fam:
        used = st.get("calls", {}).get(fam, 0)
        bud = st.get("budgets", {}).get(fam, 999)
        if used >= bud:
            bucket_over.append(fam)
    over = wall_over or bool(bucket_over)

    if over and seat == "synth":
        st["status"] = "over_budget"
        st["mine_flags"]["needs_over_budget_mine"] = True
        save(run, st)
        print("[触顶放行] synth 出薄包；正文必须含「预算触顶」雷，assemble 会核验。")
        if st.get("pipeline_version") == "v0.3":
            check_roles(run, st)
        else:
            check_hetero(run, st)
        if st.get("claude_degraded"):
            print("[降级] synth 走 GPT 通道（gpt-5.6-sol high），正文挂「synth 降级」雷。")
        return

    if over and seat != "synth":
        if bucket_over == ["gemini"] and not wall_over:
            st["mine_flags"]["needs_gemini_starved_mine"] = True
            save(run, st)
            print("[Gemini 触顶] Gemini 子代理停跑，GPT/Claude 继续。薄包挂「Gemini 发散发不足」雷。")
            add_mine(run, "Gemini 子预算触顶，发散不充分", "Gemini 桶达上限",
                     "提高 QC_GEMINI_BUDGET 或减少视角数")
            sys.exit(3)
        st["status"] = "over_budget"
        st["mine_flags"]["needs_over_budget_mine"] = True
        save(run, st)
        why = []
        if wall_over: why.append(f"墙钟 {wall_min:.0f}>{MAX_WALL_MIN}min")
        for f in bucket_over: why.append(f"{f}桶满")
        print(f"[触顶] {'；'.join(why)}。§4.2：停所有在跑分支，立即调 synth 出薄包，正文挂「预算触顶」雷。不得同步打断用户（§4.1）。")
        sys.exit(3)

    if seat == "synth":
        if st.get("pipeline_version") == "v0.3":
            check_roles(run, st)
        else:
            check_hetero(run, st)
        if st.get("claude_degraded"):
            print("[降级] synth 走 GPT 通道（gpt-5.6-sol high），正文挂「synth 降级」雷。")


def precall(run, seat):
    """v0.2.1: flock 排他锁包整个 precall，防多子代理并行时 state.json 读写竞争。"""
    lockp = state_path(run) + ".lock"
    with open(lockp, "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            _precall_body(run, seat)
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)


def rerun(run):
    st = load(run)
    if st["reruns_used"] >= MAX_RERUNS:
        print(f"[触顶] 增量重跑已达上限 {MAX_RERUNS} 次。以现有结论收束；还需更多 → 开新 run。")
        sys.exit(3)
    st["reruns_used"] += 1
    st["status"] = "running"
    st["started_at"] = time.time()
    st.setdefault("budgets", {})
    for fam in ("gemini", "gpt", "claude"):
        st["budgets"][fam] = st["budgets"].get(fam, 0) + RERUN_EXTRA.get(fam, 0)
    save(run, st)
    print(f"[qc-guard] 增量重跑 {st['reruns_used']}/{MAX_RERUNS}：墙钟重计，各桶追加 "
          f"Gemini+{RERUN_EXTRA['gemini']}/GPT+{RERUN_EXTRA['gpt']}/Claude+{RERUN_EXTRA['claude']}。只重跑受影响分支。")


def set_status(run, val):
    if val not in ("rejected", "parked"):
        print("总控只可设 rejected|parked；running/delivered/over_budget 由 guard/assemble 管。")
        sys.exit(1)
    st = load(run)
    st["status"] = val
    save(run, st)
    print(f"[qc-guard] {run} → {val}")


def _classify_claude_failure_log(content):
    """只按已保存的失败证据做轻量分类；未命中时不猜原因。"""
    # Aggregate logs retain partial stdout for audit, but model prose is not a
    # diagnostic channel and must never decide the failure classification.
    diagnostic = content.split("\n## stdout-evidence-only\n", 1)[0]
    text = diagnostic.lower()
    overload_markers = ("overload", "overloaded_error", "server-side issue", "server side issue")
    if "529" in text and any(marker in text for marker in overload_markers):
        return "Claude 服务端过载（HTTP 529）"
    if "qc_claude_timeout_seconds=" in text:
        return "Claude 调用超时（超过配置上限）"
    if "rate limit" in text or "quota" in text:
        return "疑似额度/频率限制"
    if "login" in text or "auth" in text:
        return "疑似登录/认证问题"
    if "timeout" in text or "timed out" in text:
        return "疑似超时"
    return "原因未分类"


def _read_claude_failure_log(run, log_path):
    """只读取当前 run 内的聚合失败证据，返回相对路径和轻量分类。"""
    run_dir = os.path.abspath(os.path.join(ROOT, "runs", run))
    if not log_path:
        return None, "原因未分类"
    resolved = os.path.abspath(log_path)
    try:
        if os.path.commonpath([run_dir, resolved]) != run_dir or not os.path.isfile(resolved):
            return None, "原因未分类"
        with open(resolved, "rb") as log_file:
            content = log_file.read(262144).decode("utf-8", errors="replace")
    except (OSError, ValueError):
        return None, "原因未分类"
    relative = os.path.relpath(resolved, run_dir).replace(os.sep, "/")
    return relative, _classify_claude_failure_log(content)


def _refresh_active_mines(run):
    """Claude 失败后原子刷新当前 run 的活跃雷快照。"""
    target = os.path.join(ROOT, "runs", run, "active_mines.md")
    temp = f"{target}.tmp.{os.getpid()}"
    try:
        result = subprocess.run(
            [sys.executable, os.path.abspath(__file__), "mines-check"],
            check=True, capture_output=True, text=True, timeout=5,
        )
        with open(temp, "w", encoding="utf-8") as active_file:
            active_file.write(result.stdout)
        os.replace(temp, target)
    except Exception as exc:
        if os.path.exists(temp):
            os.unlink(temp)
        print(f"[警告] active_mines.md 刷新失败：{exc}", file=sys.stderr)


def claude_failed(run, log_path=None):
    relative_log, classification = _read_claude_failure_log(run, log_path)
    st = load(run)
    st["claude_degraded"] = True
    st["mine_flags"]["needs_degraded_mine"] = True
    st["claude_failure"] = {
        "recorded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "classification": classification,
    }
    if relative_log:
        st["claude_failure"]["log"] = relative_log
    save(run, st)
    evidence = f"；原因见 {relative_log}" if relative_log else "；未保存错误日志"
    desc = f"synth 降级：Claude 调用失败，改用 gpt-5.6-sol high 收口（{classification}{evidence}）"
    rollback = "查看失败日志；修复后在下次 run 重试 Claude，本次保留 GPT 兜底"
    add_mine(run, desc, "Claude synth 调用返回非零状态", rollback)
    _refresh_active_mines(run)
    print(f"[降级] Claude 调用失败，synth 将走 GPT 通道（gpt-5.6-sol high）。{classification}{evidence}。")


def _framework_risk_summary(content):
    """从批判席原文提取最多 3 条可见风险，避免把整份产出塞进状态。"""
    skip = ("分支划分是否可用", "only_given_context", "no_rereworking", "all_evidenced")
    risks = []
    for raw in content.splitlines():
        line = raw.strip()
        if not line.startswith("- ") or any(token in line for token in skip):
            continue
        risks.append(line[2:].strip())
        if len(risks) == 3:
            break
    return "；".join(risks) or "批判席判定分支划分不可用；具体风险见 framework_critique.md"


def framework_unresolved(run, critique_path):
    """记录框架已异源批判但未收敛；不阻塞后续 research。"""
    if not os.path.exists(critique_path):
        print(f"框架批判文件不存在: {critique_path}")
        sys.exit(1)
    with open(critique_path, encoding="utf-8") as critique_file:
        content = critique_file.read()
    summary = _framework_risk_summary(content)
    st = load(run)
    st.setdefault("mine_flags", {})["needs_framework_unresolved_mine"] = True
    st["framework_unresolved"] = {
        "marked_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "critique_file": os.path.relpath(critique_path, ROOT),
        "summary": summary,
    }
    save(run, st)
    add_mine(run, f"框架风险未收敛：{summary}",
             "框架批判席判定不可用",
             "保留批判原文进入调研；用户回包后只重跑受影响分支")
    print(f"[框架带病推进] 已登记「框架风险未收敛」雷：{summary}。停止修订 opener，继续 research。")


def mines_check():
    mp = os.path.join(ROOT, "ledgers", "mines.json")
    data = json.load(open(mp, encoding="utf-8")) if os.path.exists(mp) else {"mines": []}
    act = [m for m in data["mines"] if m.get("status") == "active"]
    trig = [m for m in act if m.get("triggered_pending")]
    print(f"# 开场自查：活跃雷 {len(act)} 枚（上限 {MAX_ACTIVE_MINES}），触发待通报 {len(trig)} 枚")
    print()
    for m in act:
        flag = " ⚠️ 触发待通报" if m.get("triggered_pending") else ""
        print(f"- [{m['id']}] {m['desc']}（触发: {m['trigger']}；回退: {m['rollback']}；已通报 {m.get('notified_count', 0)} 次）{flag}")
    if trig:
        print("\n[看护] 触发雷入正文置顶通报，封顶 1 枚；同一枚雷正文通报至多 1 次，之后进附件累计（§5.1/§6）。")
    if len(act) > MAX_ACTIVE_MINES:
        print(f"\n[雷债] 活跃雷 {len(act)} > {MAX_ACTIVE_MINES}：本次决策单必须出一道「雷单清理/合并」题（§6）。")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "init":
        init(sys.argv[2])
    elif cmd == "precall":
        precall(sys.argv[2], sys.argv[3])
    elif cmd == "rerun":
        rerun(sys.argv[2])
    elif cmd == "set-status":
        set_status(sys.argv[2], sys.argv[3])
    elif cmd == "mines-check":
        mines_check()
    elif cmd == "claude-failed":
        claude_failed(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    elif cmd == "framework-unresolved":
        framework_unresolved(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
        sys.exit(1)
