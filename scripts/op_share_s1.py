#!/usr/bin/env python3
"""Does S1 (distinct valid producer->consumer pairs) just track how often a policy picks INSERT_PRODUCER?
For every 3h main evaluation run: share of INSERT_PRODUCER among executed actions (episodes_*.jsonl, streamed)
and S1 of the final corpus (chain_metrics). Prints a per-run table and the Spearman correlation.
Output: results/eval/op_share_s1.json"""
import sys, os, glob, json, re, numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from chain_metrics import run as chain_run
R = "/home/hyunjung/work/Winkernel_RL"
OPS = re.compile(r'"ops": \[([^\]]*)\]')


def op_share(sd):
    n = ip = 0
    for f in glob.glob(f"{sd}/work/rl/episodes_*.jsonl"):
        with open(f) as fh:
            for line in fh:
                m = OPS.search(line)
                if not m or not m.group(1): continue
                ops = m.group(1).split(", ")
                n += len(ops); ip += sum(o == '"INSERT_PRODUCER"' for o in ops)
    return ip / n if n else None


def rank(x):
    o = np.argsort(x); r = np.empty(len(x)); r[o] = np.arange(len(x)); return r


out = {}
for ad in sorted(glob.glob(f"{R}/runs/eval/main/*")):
    a = os.path.basename(ad)
    for sd in sorted(glob.glob(f"{ad}/seed[0-9]")):
        sh = op_share(sd)
        if sh is None: continue
        s1, _, _ = chain_run(sd)
        out[f"{a}:{sd[-1]}"] = dict(arm=a, seed=int(sd[-1]), ip_share=round(sh, 4), s1=int(s1))
        print(f"{a:14s} seed{sd[-1]}  INSERT_PRODUCER {sh:.3f}  S1 {s1}", flush=True)
x = np.array([v["ip_share"] for v in out.values()]); y = np.array([v["s1"] for v in out.values()])
rho = float(np.corrcoef(rank(x), rank(y))[0, 1])
print(f"Spearman rho(INSERT_PRODUCER share, S1) = {rho:.2f}  (n = {len(x)})")
json.dump(dict(runs=out, spearman=round(rho, 3), n=len(x)), open(f"{R}/results/eval/op_share_s1.json", "w"), indent=1)
