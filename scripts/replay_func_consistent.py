#!/usr/bin/env python3
"""Functions whose replay coverage differs between two arms in EVERY seed (12h, 3 seeds each): count of covered
addresses per function per seed; report functions where min(A seeds) > max(B seeds) (and vice versa).
Output: results/eval/replay_func_consistent.json"""
import glob, json, bisect, collections, numpy as np
R = "/home/hyunjung/work/Winkernel_RL"; CA = f"{R}/results/cov_analysis"
funcs = []
for l in open(f"{CA}/funcs.csv"):
    n, a, b = l.strip().rsplit(",", 2); funcs.append((int(a, 16), int(b, 16), n))
funcs.sort(); st = np.array([f[0] for f in funcs]); en = np.array([f[1] for f in funcs])
def per_func(z):
    zz = np.load(z); acc = set()
    for k in zz.files:
        if k.startswith("n"):
            e = zz[k]; acc.update((e >> np.uint64(32)).tolist()); acc.update((e & np.uint64(0xffffffff)).tolist())
    a = np.array(sorted(acc)); i = np.searchsorted(st, a, side="right") - 1
    ok = (i >= 0) & (a <= en[np.clip(i, 0, None)])
    return collections.Counter(funcs[j][2] for j in i[ok])
P = {arm: [per_func(z) for z in sorted(glob.glob(f"{R}/results/cov_replay/long_{arm}_s*.npz"))] for arm in ("rule", "ppo_res", "random")}
out = {}
for A in P:
    for B in P:
        if A == B: continue
        names = set().union(*P[A], *P[B]); res = []
        for n in names:
            a = [c[n] for c in P[A]]; b = [c[n] for c in P[B]]
            if min(a) > max(b): res.append((n, a, b, min(a) - max(b)))
        res.sort(key=lambda r: -r[3]); out[f"{A}>{B}"] = res
        print(f"{A} > {B} in every seed: {len(res)} functions, addrs margin sum {sum(r[3] for r in res)}; top: " +
              "; ".join(f"{n} {a} vs {b}" for n, a, b, _ in res[:6]))
json.dump(out, open(f"{R}/results/eval/replay_func_consistent.json", "w"), indent=1)
