#!/usr/bin/env python3
"""Final eval analysis: AUC (primary), final edges, S1/S2 (chains), S4 exec-AUC, with bootstrap 95% CI of
arm differences across seeds. Usage: final_analysis.py [split=main]"""
import sys, os, glob, numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from chain_metrics import run as chain_run
E = "/home/hyunjung/work/Winkernel_RL/runs/eval"; H = 3 * 3600
split = sys.argv[1] if len(sys.argv) > 1 else "main"
def load(p):
    t=[];e=[];x=[]
    for l in open(p):
        if l.startswith('#'): continue
        v=l.split(';'); t.append(float(v[0])); e.append(float(v[12])); x.append(float(v[11]))
    return np.array(t),np.array(e),np.array(x)
data = {}
for ad in sorted(glob.glob(f"{E}/{split}/*")):
    a = os.path.basename(ad)
    for sd in sorted(glob.glob(f"{ad}/seed[0-9]")):
        if not os.path.exists(f"{sd}/DONE"): continue
        s = int(sd[-1]); t,e,x = load(f"{sd}/work/stats.csv")
        g = np.linspace(0, H, 1081); auc = np.trapezoid(np.interp(g, t, e, left=0), g) / H
        s1, s2, _ = chain_run(sd)
        data.setdefault(a, {})[s] = dict(auc=auc, fe=float(e[t <= H][-1]), s1=s1, s2=s2, x=x, e=e, xps=x[-1]/max(t[-1],1))
# S4: exec-AUC up to min total execs per seed
for s in (1, 2, 3):
    arms = [a for a in data if s in data[a]]
    if not arms: continue
    N = min(data[a][s]["x"][-1] for a in arms)
    for a in arms:
        d = data[a][s]; g = np.linspace(0, N, 800); d["s4"] = np.trapezoid(np.interp(g, d["x"], d["e"], left=0), g) / N
M = ["auc", "fe", "s1", "s2", "s4", "xps"]
print(f"# {split}: per-arm mean (n seeds)\n| arm | n | " + " | ".join(M) + " |\n|" + "---|" * (len(M) + 2))
for a in sorted(data):
    v = data[a]; print(f"| {a} | {len(v)} | " + " | ".join(f"{np.mean([v[s][m] for s in v]):,.2f}" if m == "s2" else f"{np.mean([v[s][m] for s in v]):,.0f}" for m in M) + " |")
rng = np.random.default_rng(0)
def boot(a, b, m):
    A = [data[a][s][m] for s in sorted(data[a])]; B = [data[b][s][m] for s in sorted(data[b])]
    diffs = [np.mean(rng.choice(A, len(A))) - np.mean(rng.choice(B, len(B))) for _ in range(10000)]
    return np.mean(A) - np.mean(B), np.percentile(diffs, 2.5), np.percentile(diffs, 97.5)
print("\n# differences (bootstrap 95% CI over seeds, 10k)")
for a, b in [("a2c","ppo"),("dqn","ppo"),("sac","ppo"),("bandit","ppo"),("sac","random"),("sac","rule"),("ppo_res_st","rule"),("ppo_res_st","random"),("ppo_res_st","ppo_res"),("ppo_res_st","ppo"),("ppo_res","rule"),("ppo_res","random"),("ppo_res","ppo"),("ppo_res","ppo_bc"),("ppo_bc","rule"),("ppo_bc","ppo"),("ppo_bc","random"),("ppo","random"),("ppo","rule"),("ppo","ppo_nostatus"),("ppo","default")]:
    if a in data and b in data:
        print(f"{a} - {b}: " + "; ".join("%s %+.0f [%+.0f, %+.0f]" % ((m,) + boot(a, b, m)) if m != "s2" else "%s %+.3f [%+.3f, %+.3f]" % ((m,) + boot(a, b, m)) for m in ("auc","fe","s1","s2","s4")))
