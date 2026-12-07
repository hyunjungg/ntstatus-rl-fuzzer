#!/usr/bin/env python3
"""QEMU restart ('no-response detected') vs coverage jumps. Restarts show up in stats.csv as rows with no
new executions; we sum the edge gain in the 10 min after each such stall and compare final edges with that
gain removed. Output: results/eval/why_rule_restarts.json"""
import glob, json, os, numpy as np
R = "/home/hyunjung/work/Winkernel_RL/runs"
out = []
for d in sorted(glob.glob(f"{R}/eval_long/*/seed[0-9]") + glob.glob(f"{R}/eval/main/*/seed[0-9]")):
    if not os.path.exists(f"{d}/work/stats.csv"): continue
    rs = [l.split(";") for l in open(f"{d}/work/stats.csv").read().split("\n")[1:] if l]
    s = np.array([int(r[0]) for r in rs]); ex = np.array([int(r[11]) for r in rs]); ed = np.array([int(r[12]) for r in rs])
    restarts = open(f"{d}/stdout.log", errors="ignore").read().count("no-response detected")
    stall = [i for i in range(2, len(s)) if ex[i] == ex[i-1] == ex[i-2] and ed[i-2] > 0]   # >=2 rows w/o execs
    starts = []
    for i in stall:
        if i - 1 not in stall and (not starts or s[i] - s[starts[-1]] > 600): starts.append(i)
    out.append(dict(run=d.split("runs/")[1], restarts=restarts, s=s, ed=ed, starts=starts, final=int(ed[-1])))
def at(o, t): return o["ed"][min(np.searchsorted(o["s"], t), len(o["ed"]) - 1)]
for o in out:   # excess = gain in 10 min after stall minus mean gain of restart-free runs of the same eval in that window
    ref = [r for r in out if r["restarts"] == 0 and r["run"].split("/")[0] == o["run"].split("/")[0]]
    win = []
    for i in o["starts"]:
        t = o["s"][i]; g = int(at(o, t + 600) - o["ed"][i])
        base = float(np.mean([at(r, t + 600) - at(r, t) for r in ref])); win.append((round(t / 3600, 2), g, round(base)))
    o["stalls"] = win; o["post_restart_gain"] = int(sum(max(g - b, 0) for _, g, b in win))
for o in out: del o["s"], o["ed"], o["starts"]
json.dump(out, open("/home/hyunjung/work/Winkernel_RL/results/eval/why_rule_restarts.json", "w"), indent=1)
for o in out:
    if o["restarts"] or o["post_restart_gain"]:
        print(f"{o['run']:28s} restarts={o['restarts']} final={o['final']} gain10min={o['post_restart_gain']} {o['stalls']}")
for grp in ("eval_long", "eval/main"):
    arms = sorted({o["run"].split("/")[-2] for o in out if o["run"].startswith(grp)})
    print("\n", grp)
    for a in arms:
        rr = [o for o in out if o["run"].startswith(grp) and o["run"].split("/")[-2] == a]
        f = [o["final"] for o in rr]; f2 = [o["final"] - o["post_restart_gain"] for o in rr]
        print(f"  {a:13s} final mean {np.mean(f):8.0f}  minus post-restart gain {np.mean(f2):8.0f}  restarts {[o['restarts'] for o in rr]}")
