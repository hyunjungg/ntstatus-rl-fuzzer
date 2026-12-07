#!/usr/bin/env python3
"""Seed-paired differences for the headline comparisons (robustness check for the n=3 unpaired bootstrap).

For arms A, B evaluated with the same seed numbers, d_s = A_s - B_s (seed s of an RL arm uses the policy
trained with seed s; all arms share the initial corpus). Reports the per-seed differences, their mean,
a t-interval with df = n-1 (t_{0.975,2} = 4.303 for n=3), and whether all seeds agree in sign.
With n=3 the unpaired percentile bootstrap has only 10 distinct resamples per arm and understates
uncertainty; the t-interval is the conservative companion.
Metrics: s1, s2, s4, in-fuzz auc from final corpora (chain_metrics / stats.csv), replay final edges and replay AUC
from results/eval/replay_cov.json. Output: results/eval/paired_stats.json"""
import sys, os, glob, json, numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from chain_metrics import run as chain_run
R = "/home/hyunjung/work/Winkernel_RL"; H = 3 * 3600
T975 = {2: 4.303, 1: 12.706}


def load(p):
    t, e, x = [], [], []
    for l in open(p):
        if l.startswith('#'): continue
        v = l.split(';'); t.append(float(v[0])); e.append(float(v[12])); x.append(float(v[11]))
    return np.array(t), np.array(e), np.array(x)


def corpus_metrics(root, horizon):
    data = {}
    for ad in sorted(glob.glob(f"{root}/*")):
        a = os.path.basename(ad)
        for sd in sorted(glob.glob(f"{ad}/seed[0-9]")):
            if not os.path.exists(f"{sd}/DONE") and not os.path.exists(f"{sd}/work/stats.csv"): continue
            s = int(sd[-1]); t, e, x = load(f"{sd}/work/stats.csv")
            s1, s2, _ = chain_run(sd)
            g = np.linspace(0, horizon, 1081)   # in-fuzz edge AUC, same definition as final_analysis.py
            auc = float(np.trapezoid(np.interp(g, t, e, left=0), g) / horizon)
            data.setdefault(a, {})[s] = dict(s1=s1, s2=s2, x=x, e=e, auc=auc)
    for s in {s for a in data for s in data[a]}:
        arms = [a for a in data if s in data[a]]
        N = min(data[a][s]["x"][-1] for a in arms)
        for a in arms:
            d = data[a][s]; g = np.linspace(0, N, 800)
            d["s4"] = float(np.trapezoid(np.interp(g, d["x"], d["e"], left=0), g) / N)
    return data


def paired(data, a, b, m):
    S = sorted(set(data.get(a, {})) & set(data.get(b, {})))
    d = np.array([data[a][s][m] - data[b][s][m] for s in S], dtype=float)
    n = len(d); mean = float(d.mean()); half = T975[n - 1] * d.std(ddof=1) / np.sqrt(n)
    return dict(seeds=S, diffs=[round(float(v), 4) for v in d], mean=round(mean, 4),
                t_lo=round(mean - half, 4), t_hi=round(mean + half, 4),
                same_sign=bool((d > 0).all() or (d < 0).all()))


out = {}
main = corpus_metrics(f"{R}/runs/eval/main", H)
long_ = corpus_metrics(f"{R}/runs/eval_long", 12 * 3600)
conf = corpus_metrics(f"{R}/runs/eval/confirm", H)
held = corpus_metrics(f"{R}/runs/eval/heldout", H)
for s in (4, 5, 6):   # confirm baselines live under confirm/ too; merge if they were run under main seeds 4-6
    pass
rc = json.load(open(f"{R}/results/eval/replay_cov.json"))
rep = {"main": {}, "long": {}}
for v in rc.values():
    rep[v["grp"]].setdefault(v["arm"], {})[v["seed"]] = dict(rep_fe=v["replay_edges"], rep_auc=v["auc"])

jobs = [("main", main, "ppo_res", "rule", "s1"), ("main", main, "ppo_res", "random", "s1"),
        ("main", main, "ppo", "rule", "s1"), ("main", main, "ppo", "random", "s1"),
        ("main", main, "ppo", "rule", "s2"), ("main", main, "ppo_res", "rule", "s2"),
        ("main", main, "ppo", "ppo_nostatus", "s1"), ("main", main, "ppo", "ppo_nostatus", "s2"), ("main", main, "ppo", "ppo_nostatus", "s4"),
        ("long", long_, "ppo_res", "rule", "s1"), ("long", long_, "ppo_res", "random", "s1"),
        ("confirm", conf, "sac", "rule", "s1"), ("confirm", conf, "sac", "random", "s1"),
        ("heldout", held, "ppo", "random", "auc"), ("main", main, "dqn", "ppo", "auc")]   # in-fuzz AUC (not replayed)
for grp, D, a, b, m in jobs:
    if a in D and b in D: out[f"{grp}:{a}-{b}:{m}"] = paired(D, a, b, m)
for grp in ("main", "long"):
    D = rep[grp]
    for a, b in [("ppo_res", "rule"), ("ppo_res", "random"), ("rule", "random"), ("ppo", "rule"), ("ppo", "bandit"),
                 ("sac", "rule"), ("a2c", "rule"), ("ppo", "random")]:
        for m in ("rep_auc", "rep_fe"):
            if a in D and b in D: out[f"{grp}:{a}-{b}:{m}"] = paired(D, a, b, m)
json.dump(out, open(f"{R}/results/eval/paired_stats.json", "w"), indent=1)
for k, v in out.items():
    print(f"{k:40s} mean {v['mean']:+10.3f}  t95 [{v['t_lo']:+10.3f}, {v['t_hi']:+10.3f}]  per-seed {v['diffs']}  same_sign={v['same_sign']}")
