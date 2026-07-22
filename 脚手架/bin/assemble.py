#!/usr/bin/env python3
"""群策 · 薄包出厂机检 + 拆分 v0.2（协议 §5/§6 M/C 型 + §4.5 三层异源雷 + 引用机检）。
用法: assemble.py <run_id> <synth_raw文件>
v0.2 新增：
  - 三层异源雷核验（mine_flags 全量：框架/事实/对抗/降级/Gemini不足/触顶）
  - 分歧图引用机检（每个对抗席文件至少在附件出现1次，防 synth 改写吞分歧）
  - partial-adv 修复（adv 家族<2 且非触顶 → FAIL，修 v0.1 漏洞：1-2 席静默通过）
"""
import json, os, re, sys, time, glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BODY_TARGET = int(os.environ.get("QC_BODY_TARGET_CHARS", 900))
BODY_TOLERANCE = int(os.environ.get("QC_BODY_TOLERANCE_CHARS", 100))
MAX_BODY = int(os.environ.get("QC_MAX_BODY_CHARS", BODY_TARGET + BODY_TOLERANCE))
MAX_Q = int(os.environ.get("QC_MAX_QUESTIONS", 3))
MAX_SUM = int(os.environ.get("QC_MAX_SUMMARY_SENT", 5))
MAX_QS = int(os.environ.get("QC_MAX_Q_SENT", 6))
FORBIDDEN = ["见附件", "详见", "参见"]


def sents(t):
    return len(re.findall(r"[。！？!?]", t))


def sec(body, name):
    m = re.search(rf"^##\s*{name}[^\n]*$(.*?)(?=^##\s|\Z)", body, re.M | re.S)
    return m.group(1) if m else None


run, raw_path = sys.argv[1], sys.argv[2]
rd = os.path.join(ROOT, "runs", run)
sp = os.path.join(rd, "state.json")
if not os.path.exists(sp):
    print(f"run 不存在或未初始化: {run}"); sys.exit(1)
if not os.path.exists(raw_path):
    print(f"synth 产出文件不存在: {raw_path}"); sys.exit(1)
raw = open(raw_path, encoding="utf-8").read()
st = json.load(open(sp, encoding="utf-8"))
errs = []
warnings = []

# ── 拆分 ──
marks = sorted((mm.start(), mm.group(1)) for mm in re.finditer(r"(?m)^#\s*(薄包|附件)", raw))
parts = {}
for i, (pos, name) in enumerate(marks):
    end = marks[i + 1][0] if i + 1 < len(marks) else len(raw)
    parts[name] = raw[pos:end].strip() + "\n"
body = parts.get("薄包", "")
att = parts.get("附件", "")
if not body:
    errs.append("缺「# 薄包」标记（synth 输出必须含 # 薄包 与 # 附件 两段）")
if not att:
    errs.append("缺「# 附件」——摘要永远不单独出现，假设台账物理钉死随包（§6）")
else:
    for need in ("假设台账", "分歧图"):
        if need not in att:
            errs.append(f"附件缺「{need}」（§5.2/§6）")

if body:
    with open(os.path.join(rd, "薄包.md"), "w", encoding="utf-8") as f:
        f.write(body)
if att:
    os.makedirs(os.path.join(rd, "attachments"), exist_ok=True)
    with open(os.path.join(rd, "attachments", "附件.md"), "w", encoding="utf-8") as f:
        f.write(att)

# ── v0.2 新增：分歧图引用机检（每个对抗席文件至少被引1次） ──
adv_files = glob.glob(os.path.join(rd, "adv", "*.md"))
adv_names = [os.path.basename(p) for p in adv_files]
if att and adv_names:
    for an in adv_names:
        if an not in att:
            errs.append(f"分歧图未引用对抗席产出 {an}（§4.4 引用纪律：各席原文必须逐条引用，不得改写）")

# ── v0.2 新增：partial-adv 修复（adv 家族<2 且非触顶 → FAIL） ──
adv_fams = set()
for an in adv_names:
    for fam in ("claude", "gpt", "gemini"):
        if fam in an:
            adv_fams.add(fam)
if adv_files and len(adv_fams) < 2 and st.get("status") != "over_budget":
    errs.append(f"对抗席仅 {sorted(adv_fams) or '无'} 家族，非触顶状态（§4.5：对抗层需≥2家族；触顶除外）。"
                f"若触顶跳过对抗，state.status 应为 over_budget。")

# ── 正文硬检（§5.1/§5.3） ──
if body:
    head = sec(body, "包头")
    if head is None or "发起时间" not in head:
        errs.append("包头缺失或无发起时间（§5.1）")
    summ = sec(body, "摘要")
    if summ is None:
        errs.append("缺「## 摘要」")
    elif sents(summ) > MAX_SUM:
        errs.append(f"摘要 {sents(summ)} > {MAX_SUM} 句（§5.1）")
    dec = sec(body, "决策单")
    if dec is None:
        errs.append("缺「## 决策单」")
    else:
        qs = re.split(r"^###\s", dec, flags=re.M)[1:]
        if len(qs) > MAX_Q:
            errs.append(f"决策单 {len(qs)} > {MAX_Q} 题（溢出规则 §5.3）")
        if len(qs) == 0 and "本包无需裁决" not in dec:
            errs.append("决策单 0 题且未显式声明「本包无需裁决」")
        for i, q in enumerate(qs, 1):
            for k, tag in (("候选", "候选项"), ("影响", "每项影响"), ("推荐默认", "推荐默认值"), ("理由", "推荐理由")):
                if k not in q:
                    errs.append(f"题{i} 缺{tag}（四要素缺一不上单，§5.3）")
            if sents(q) > MAX_QS:
                errs.append(f"题{i} {sents(q)} > {MAX_QS} 句（§5.1）")
    for w in FORBIDDEN:
        if w in body:
            errs.append(f"正文含禁词「{w}」（题面禁止外指，§5.3）")
    mines_sec = sec(body, "炸雷通报")
    if mines_sec:
        n = len(re.findall(r"^\s*-\s", mines_sec, re.M))
        if n > 1:
            errs.append(f"炸雷通报 {n} > 1 枚（§5.1 封顶 1 枚）")
    plain = re.sub(r"\s", "", body)
    if len(plain) > MAX_BODY:
        errs.append(
            f"正文 {len(plain)} > 柔性上限 {MAX_BODY} 字（目标 {BODY_TARGET}）；"
            "定向压缩一次，仍超出时沿用既有二次放行出口"
        )
    elif len(plain) > BODY_TARGET:
        warnings.append(
            f"正文 {len(plain)} 字进入 {BODY_TARGET + 1}-{MAX_BODY} 字容差区；不阻塞交付"
        )

    # ── v0.2：三层异源雷 + 降级雷全量核验（mine_flags → 正文对应雷） ──
    mf = st.get("mine_flags", {})
    mine_checks = [
        ((mf.get("needs_over_budget_mine") or st.get("status") == "over_budget"), ["预算触顶"]),
        (mf.get("needs_same_source_mine"), ["同源对抗", "未经对抗"]),
        (mf.get("needs_framework_mine"), ["框架未经异源检验"]),
        (mf.get("needs_framework_unresolved_mine"), ["框架风险未收敛"]),
        (mf.get("needs_fact_mine"), ["事实层未经异源检验"]),
        ((mf.get("needs_degraded_mine") or st.get("claude_degraded")), ["synth 降级"]),
        (mf.get("needs_gemini_starved_mine"), ["Gemini 发散发不足"]),
        (mf.get("needs_hat_gap_mine"), ["帽子缺席"]),
    ]
    for flag, words in mine_checks:
        if flag and not any(w in body for w in words):
            errs.append(f"正文缺「{words[0]}」雷（state mine_flags 标记需要）")

# ── 判定 ──
if errs:
    st["assemble_fails"] = st.get("assemble_fails", 0) + 1
    with open(sp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=2)
    print("FAIL")
    for e in errs:
        print(" -", e)
    if st["assemble_fails"] >= 2:
        with open(os.path.join(ROOT, "ledgers", "regression.md"), "a", encoding="utf-8") as f:
            f.write(f"\n- {time.strftime('%Y-%m-%d %H:%M')} run {run}：薄包机检 2 次未过仍放行。未过项：{'；'.join(errs)}\n")
        st["status"] = "delivered"
        with open(sp, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=2)
        print("[放行] 已 FAIL 2 次：按原样交付，记 regression.md。")
        sys.exit(0)
    print("→ 把以上原因存成文件，连同 synth_raw 一起作上下文再调一次 synth，重新 assemble。")
    sys.exit(2)

st["status"] = "delivered"
with open(sp, "w", encoding="utf-8") as f:
    json.dump(st, f, ensure_ascii=False, indent=2)
plain = re.sub(r"\s", "", body)
for warning in warnings:
    print("WARN", warning)
print(
    f"PASS 正文 {len(plain)} 字（目标 {BODY_TARGET}，柔性上限 {MAX_BODY}）。"
    f"交付物: runs/{run}/薄包.md + attachments/附件.md。"
)
