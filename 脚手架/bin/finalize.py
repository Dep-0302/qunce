#!/usr/bin/env python3
"""群策 · 落章版终包生成 v0.2（协议 §2.2/§5.3：薄包 + 用户裁决 → 群力入口规格包 schema）。
用法: finalize.py <run_id> <薄包文件> <用户裁决文件>
产出: runs/<run>/final_stamped.md（落章版终包，可升格进群力）
schema: 目标/约束/排除项/毛坯切分，逐条带成色戳（[verified-fact]/[unverified-consensus]/[bet]/[fit-checked]）
时序（§5.3）：出厂时 fit-checked 恒 0 枚；用户裁决落章后的版本才升格（本工具做的就是这个）。
"""
import json, os, re, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
run = sys.argv[1]
body_path = sys.argv[2]
ruling_path = sys.argv[3]
rd = os.path.join(ROOT, "runs", run)
out = os.path.join(rd, "final_stamped.md")

if not os.path.exists(body_path):
    print(f"薄包文件不存在: {body_path}"); sys.exit(1)
body = open(body_path, encoding="utf-8").read()
ruling = open(ruling_path, encoding="utf-8").read() if os.path.exists(ruling_path) else ""
st = json.load(open(os.path.join(rd, "state.json"), encoding="utf-8"))


def sec(text, name):
    m = re.search(rf"^##\s*{name}[^\n]*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else ""


summary = sec(body, "摘要") or "（无摘要）"
dec = sec(body, "决策单") or ""

# 解析用户裁决：每题拍板（格式：题1: A / 题2: B / 全默认）
rulings = {}
all_default = False
for line in ruling.splitlines():
    if "全默认" in line:
        all_default = True
        continue
    m = re.match(r"\s*题?\s*(\d+)\s*[:：]\s*(.+)", line)
    if m:
        rulings[m.group(1)] = m.group(2).strip()

doc = []
doc.append("# 落章版终包（final_stamped）")
doc.append("")
doc.append(f"- run_id: {run}")
doc.append(f"- 落章时间: {time.strftime('%Y-%m-%d %H:%M')}")
doc.append(f"- synth 收口: {'GPT（降级，未经 Claude）' if st.get('claude_degraded') else 'Claude'}")
doc.append(f"- 用户裁决: {'全默认采纳（全部挂雷，§6）' if all_default else f'逐题拍板 {len(rulings)} 题'}")
doc.append("")

doc.append("## 目标（来自原始问题 + 摘要）")
doc.append(f"- [fit-checked] {summary.splitlines()[0][:200] if summary else '（无）'}")
doc.append("")

doc.append("## 约束（来自决策单用户拍板；落章即升 [fit-checked]）")
qs = re.split(r"^###\s", dec, flags=re.M)[1:] if dec else []
if not qs:
    doc.append("- （本包无决策单题）")
for i, q in enumerate(qs, 1):
    title = q.split("\n")[0].strip()
    if str(i) in rulings:
        doc.append(f"- [fit-checked] {title} → 用户裁决: {rulings[str(i)]}")
    elif all_default:
        doc.append(f"- [bet] {title} → 全默认采纳（挂雷）")
    else:
        doc.append(f"- [bet] {title} → 用户未裁决（挂雷）")
doc.append("")

doc.append("## 排除项（来自假设台账中被用户否决的；无则空）")
doc.append("- （无显式排除项；全默认采纳的假设见雷单 ledgers/mines.json）")
doc.append("")

doc.append("## 毛坯切分（供群力入口分诊，§2.2）")
doc.append("- [bet] 本终包按群策协议 §2.2 升格为群力入口规格包")
doc.append("- [bet] 群力 v0.4 三处 diff 落地前，本文件仅作群力「用户目标梳理」人工输入，不声称机器对接")
doc.append("")

doc.append("## 原薄包全文（备查）")
doc.append("")
doc.append(body)

# 校验备注
notes = []
fit_count = "\n".join(doc).count("[fit-checked]")
if all_default:
    notes.append("用户选全默认：所有约束标 [bet] + 挂雷（§6 全默认=全部挂雷采纳）")
if st.get("claude_degraded"):
    notes.append("synth 降级：本包经 GPT 收口，未经 Claude（§4.7），用户落章时已知悉")
if not rulings and not all_default:
    notes.append("用户未提供裁决文件或裁决为空：所有约束挂雷待用户补裁决")
if notes:
    doc.append("")
    doc.append("## 校验备注")
    for n in notes:
        doc.append(f"- {n}")

with open(out, "w", encoding="utf-8") as f:
    f.write("\n".join(doc))
print(f"[qc-finalize] 落章版终包 → {out}")
print(f"  fit-checked: {fit_count} 枚（用户拍板项）")
print(f"  synth 收口: {'GPT（降级）' if st.get('claude_degraded') else 'Claude'}")
if all_default:
    print("  ⚠️ 全默认采纳：所有约束挂雷（§6）")
