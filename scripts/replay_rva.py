#!/usr/bin/env python3
"""Per-arm set of covered ntoskrnl RVAs (edge sources and targets) from the 12h replay of all 3 seeds
(results/cov_replay/long_<arm>_s*.npz) -> results/cov_analysis/<arm>_rva.npy,
plus per-function block coverage per seed for the functions shown in the deck."""
import glob, json, bisect, collections, numpy as np
R = "/home/hyunjung/work/Winkernel_RL"; CA = f"{R}/results/cov_analysis"
cfg = json.load(open(f"{CA}/cfg.json"))
out = {}
for arm in ("rule", "ppo_res", "random"):
    per_seed = {}
    for z in sorted(glob.glob(f"{R}/results/cov_replay/long_{arm}_s*.npz")):
        zz = np.load(z); acc = set()
        for k in zz.files:
            if k.startswith("n"):
                e = zz[k]; acc.update((e >> np.uint64(32)).tolist()); acc.update((e & np.uint64(0xffffffff)).tolist())
        per_seed[z[-5]] = np.array(sorted(acc), dtype=np.int64)
    allv = np.unique(np.concatenate(list(per_seed.values())))
    np.save(f"{CA}/{arm}_rva.npy", allv)
    def hits(arr, fn):
        return sum(1 for b in cfg[fn]["blocks"] if (lambda i: i < len(arr) and arr[i] <= b["e"])(np.searchsorted(arr, b["s"])))
    out[arm] = {fn: dict(union=hits(allv, fn), seeds={s: hits(a, fn) for s, a in per_seed.items()}) for fn in cfg}
    out[arm]["_addrs"] = dict(union=int(len(allv)), seeds={s: int(len(a)) for s, a in per_seed.items()})
json.dump(out, open(f"{R}/results/cov_analysis/replay_func_blocks.json", "w"), indent=1)
for arm, o in out.items():
    print(arm, o["_addrs"], {fn: (v["union"], v["seeds"]) for fn, v in o.items() if fn != "_addrs"})
