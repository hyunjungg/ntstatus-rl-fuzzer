#!/usr/bin/env python3
"""Post-hoc: why rule > ppo on coverage. Per run: corpus origin (which stage found new edges),
RL-episode stats (op mix, step wall time, global-new-edge yield per op) where logged."""
import glob, json, os, sys, collections
import msgpack, numpy as np
E = "/home/hyunjung/work/Winkernel_RL/runs/eval/main"
def meta(rd):
    out = []
    for m in glob.glob(f"{rd}/work/metadata/node_*"):
        d = msgpack.unpackb(open(m, "rb").read(), strict_map_key=False)
        i = d.get("info", {})
        out.append((i.get("time", 0), i.get("method", "?"), len(d.get("new_bytes", {}) or {}), len(d.get("new_bits", {}) or {})))
    return out
for arm in (sys.argv[1:] or ["default", "random", "rule", "ppo_nostatus", "ppo"]):
    for s in (1, 2, 3):
        rd = f"{E}/{arm}/seed{s}"
        m = meta(rd)
        by = collections.Counter(); nb = collections.Counter()
        for t, meth, a, b in m:
            by[meth] += 1; nb[meth] += a + b
        tot = sum(nb.values()) or 1
        top = ", ".join(f"{k}:{by[k]}/{100*nb[k]/tot:.0f}%" for k, _ in nb.most_common(5))
        line = f"{arm:13s} s{s} corpus={len(m):5d}  origin(count/new-bit share): {top}"
        ep = f"{rd}/work/rl/episodes_00.jsonl"
        if os.path.exists(ep):
            ops = collections.Counter(); cg = collections.Counter(); dt = []; n = 0; secs = 0; lens = []
            for l in open(ep):
                try: e = json.loads(l)
                except Exception: continue
                n += 1; secs += e.get("secs", 0); lens.append(e.get("len_end", 0))
                for j, o in enumerate(e["ops"]):
                    ops[o] += 1
                    if j: cg[o] += e["cov_global"][j]      # skip j=0 (includes baseline)
                dt += e.get("dt", [])
            T = sum(ops.values()) or 1
            line += f"\n      eps={n} steps={T} rl_secs={secs/3600:.2f}h dt_med={1000*np.median(dt):.0f}ms len={np.mean(lens):.1f}\n      ops: " + \
                    ", ".join(f"{o}:{100*ops[o]/T:.0f}%(+{cg[o]/max(ops[o],1):.2f}e/step)" for o, _ in ops.most_common())
        print(line)
