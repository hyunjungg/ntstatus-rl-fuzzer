#!/usr/bin/env python3
"""Why did `rule` get higher coverage in the 3h main eval? Per-step analysis of episode logs.
Usage: why_rule_steps.py [split=main]  -> results/eval/why_rule_steps.json (+ printed tables)"""
import json, sys, os, glob, collections
import numpy as np
from multiprocessing import Pool

E = "/home/hyunjung/work/Winkernel_RL/runs/eval"
split = sys.argv[1] if len(sys.argv) > 1 else "main"
ARMS = ["rule", "random", "ppo", "ppo_res", "sac", "a2c"]
VAL = {"VAL_HANDLE", "VAL_POINTER", "VAL_LENGTH", "VAL_PARAM", "VAL_INFOCLASS"}
BIN = 900  # 15 min


def one(path):
    arm, seed = path.split("/")[-5], path.split("/")[-4]
    d = dict(arm=arm, seed=seed, eps=0, steps=0, noop=0, cov=0, dt=0.0, len0=0, len_end=0,
             by_exit=collections.Counter(), n_exit=collections.Counter(),
             op_n=collections.Counter(), op_n1=collections.Counter(), op_cov=collections.Counter(), op_pos=collections.Counter(),
             op_rep=collections.Counter(), op_brk=collections.Counter(), op_tgtfail=collections.Counter(), op_tgt=collections.Counter(),
             tgt_before=collections.Counter(), end_cls=collections.Counter(), steps_cov=[], t_end=[], cov_ep=[], cov_ep_reg=[],
             step_dt=[])
    for line in open(path):
        try:
            e = json.loads(line)
        except Exception:
            continue
        d["eps"] += 1; d["noop"] += e.get("noop", 0); d["len0"] += e["len0"]; d["len_end"] += e.get("len_end", 0)
        for k, v in (e.get("status_classes") or {}).items(): d["end_cls"][k] += v
        exits = e.get("exits") or []; dts = e.get("dt") or []
        ce = cr = 0
        for k, (op, cg, tg) in enumerate(zip(e["ops"], e["cov_global"], e["tgt"])):
            d["steps"] += 1; d["op_n"][op] += 1
            d["cov"] += cg; ce += cg
            d["steps_cov"].append(cg)
            if k == 0:
                d["first_cov"] = d.get("first_cov", 0) + cg   # step 0 also carries the un-mutated baseline run's new edges
            else:
                d["op_cov"][op] += cg; d["op_pos"][op] += cg > 0; d["op_n1"][op] += 1
            if tg:
                b, a = tg
                d["op_tgt"][op] += 1; d["tgt_before"][b] += 1
                if b in VAL:
                    d["op_tgtfail"][op] += 1
                    if a is not None and a not in VAL and a not in ("PAD", "NO_RETURN"): d["op_rep"][op] += 1
                elif b is not None and a in VAL:
                    d["op_brk"][op] += 1
        for k, x in enumerate(exits):
            cg = e["cov_global"][k] if k < len(e["cov_global"]) else 0
            d["by_exit"][x] += cg; d["n_exit"][x] += 1
            if x == "regular": cr += cg
        for x in dts: d["dt"] += x; d["step_dt"].append(x)
        d["t_end"].append(e["t"]); d["cov_ep"].append(ce); d["cov_ep_reg"].append(cr)
    # time bins relative to first episode start
    t = np.array(d.pop("t_end")); c = np.array(d.pop("cov_ep")); cr = np.array(d.pop("cov_ep_reg"))
    t0 = t.min() - 60
    bins = np.minimum(((t - t0) // BIN).astype(int), 11)
    d["bin_cov"] = [int(c[bins == i].sum()) for i in range(12)]
    d["bin_cov_reg"] = [int(cr[bins == i].sum()) for i in range(12)]
    d["bin_steps"] = [int((bins == i).sum()) * 8 for i in range(12)]
    sc = np.sort(np.array(d.pop("steps_cov")))[::-1]
    tot = max(sc.sum(), 1)
    d["top_share"] = {f"top{p}": float(sc[:max(1, int(len(sc) * p / 1000))].sum() / tot) for p in (1, 10, 100)}
    d["pos_steps"] = int((sc > 0).sum())
    sd = np.array(d.pop("step_dt"))
    d["dt_med"] = float(np.median(sd)) if len(sd) else 0; d["dt_p90"] = float(np.percentile(sd, 90)) if len(sd) else 0
    for k, v in list(d.items()):
        if isinstance(v, collections.Counter): d[k] = dict(v)
    return d


if __name__ == "__main__":
    files = sorted(f for a in ARMS for f in glob.glob(f"{E}/{split}/{a}/seed[0-9]/work/rl/episodes_00.jsonl"))
    with Pool(min(len(files), 12)) as p:
        res = p.map(one, files)
    out = "/home/hyunjung/work/Winkernel_RL/results/eval/why_rule_steps.json"
    json.dump(res, open(out, "w"))
    print("wrote", out, len(res))
