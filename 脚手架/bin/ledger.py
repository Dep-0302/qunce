#!/usr/bin/env python3
"""群策 · 雷单与默认约束台账工具（§6 雷生命周期 / §7 学习回路）。总控经此写台账，禁止手改 JSON。
用法:
  ledger.py add-mine <run_id> "<假设/描述>" "<触发信号>" "<回退方式>"   # 返回雷 id
  ledger.py trigger <雷id>     # 标记触发（下次开场自查置顶待通报）
  ledger.py notified <雷id>    # 正文已通报：计数 +1、清 pending（同雷正文至多通报 1 次）
  ledger.py silence <雷id>     # 转静默档（仍存档可复活，不占开场自查）
  ledger.py revive <雷id>
  ledger.py add-default <run_id> "<用户拍板沉淀成的一句默认约束>"
  ledger.py list [active]
"""
import json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MP = os.path.join(ROOT, "ledgers", "mines.json")
DP = os.path.join(ROOT, "ledgers", "defaults.json")


def load(p, default):
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return default


def save(p, x):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(x, f, ensure_ascii=False, indent=2)


def now():
    return time.strftime("%Y-%m-%d %H:%M")


cmd = sys.argv[1] if len(sys.argv) > 1 else ""
m = load(MP, {"seq": 0, "mines": []})

if cmd == "add-mine":
    m["seq"] += 1
    mid = f"M{m['seq']:03d}"
    m["mines"].append({"id": mid, "source_run": sys.argv[2], "desc": sys.argv[3],
                       "trigger": sys.argv[4], "rollback": sys.argv[5], "created_at": now(),
                       "status": "active", "notified_count": 0, "triggered_pending": False})
    save(MP, m)
    print(mid)
elif cmd in ("trigger", "notified", "silence", "revive"):
    for x in m["mines"]:
        if x["id"] == sys.argv[2]:
            if cmd == "trigger":
                x["triggered_pending"] = True
                x["last_triggered"] = now()
            elif cmd == "notified":
                x["notified_count"] += 1
                x["triggered_pending"] = False
            elif cmd == "silence":
                x["status"] = "silent"
            elif cmd == "revive":
                x["status"] = "active"
            save(MP, m)
            print(f"{x['id']} → {cmd}")
            break
    else:
        print("雷 id 不存在")
        sys.exit(1)
elif cmd == "add-default":
    d = load(DP, {"defaults": []})
    d["defaults"].append({"constraint": sys.argv[3], "source_run": sys.argv[2], "confirmed_at": now()})
    save(DP, d)
    print(f"默认约束 +1（共 {len(d['defaults'])} 条）——决策单应随使用递减（§7）")
elif cmd == "list":
    only_active = len(sys.argv) > 2 and sys.argv[2] == "active"
    for x in m["mines"]:
        if only_active and x["status"] != "active":
            continue
        print(f"[{x['id']}][{x['status']}] {x['desc']}（触发: {x['trigger']}；回退: {x['rollback']}；通报 {x['notified_count']} 次）")
else:
    print(__doc__)
    sys.exit(1)
