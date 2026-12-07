#!/usr/bin/env python3
"""Per-op mean shaping/reward over the latest 20% episodes of the running training variant."""
import json, glob, collections, numpy as np
T = "/home/hyunjung/work/Winkernel_RL/runs/train"
var = [l.split()[1] for l in open(f"{T}/progress.log") if l.startswith("start")][-1]
eps = []
for f in glob.glob(f"{T}/{var}/work/rl/episodes_*.jsonl"):
    eps += [json.loads(l) for l in open(f)]
eps.sort(key=lambda e: e["t"]); late = eps[-max(1, len(eps) // 5):]
S = collections.defaultdict(list); R = collections.defaultdict(list); C = collections.defaultdict(list)
for e in late:
    rch = e.get("rch") or [0.0] * len(e["ops"])
    for o, rs, rc, rr, ch in zip(e["ops"], e["rs"], e["rc"], e["rr"], rch):
        S[o].append(rs); C[o].append(ch); R[o].append(rs + rc + rr + ch)
tot = sum(len(v) for v in S.values())
print(var, " | ".join(f"{o[:8]} {len(S[o])/tot:.2f} sh={np.mean(S[o])*1e3:+.1f} ch={np.mean(C[o])*1e3:+.1f} r={np.mean(R[o])*1e3:+.1f}" for o in sorted(S)))
