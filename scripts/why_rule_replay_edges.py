#!/usr/bin/env python3
"""Edge-level PT replay check (12h eval seed 2): for each corpus input (time order), how many replay edges
(src,dst RVA pairs from kafl cov traces) are new vs all earlier inputs of the same arm, compared with the
in-fuzzing gain (metadata new_bytes). Output: results/eval/why_rule_replay_edges.json"""
import glob, json, os, re, subprocess, collections
from multiprocessing import Pool
import msgpack, numpy as np
import sys
R = "/home/hyunjung/work/Winkernel_RL"; SIZE = 0x1047000; ARMS = sys.argv[1:] or ["rule", "ppo_res", "random"]

def bases(arm):
    out = set()
    for h in glob.glob(f"{R}/runs/cov/{arm}_s2*/**/hprintf_*.log", recursive=True):
        m = re.search(r"range ntoskrnl.exe = ([0-9a-f]+)-", open(h, errors="ignore").read())
        if m: out.add(int(m.group(1), 16))
    return sorted(out)

def edges(args):
    path, bs = args
    try: txt = open(path).read()
    except Exception: return None
    pairs = []
    for l in txt.split():
        a, _, b = l.partition(",")
        if a == "ffffffffffffffff" or not b: continue
        pairs.append((int(a, 16), int(b, 16)))
    if not pairs: return None
    cnt = {B: sum(1 for a, _ in pairs[:500] if B <= a < B + SIZE) for B in bs}
    B = max(cnt, key=cnt.get)
    if cnt[B] == 0: return None
    return {((a - B) << 32) | (b - B) for a, b in pairs if B <= a < B + SIZE and B <= b < B + SIZE}

out = {}
for arm in ARMS:
    D = f"{R}/runs/cov/inputs/{arm}_s2"; bs = bases(arm)
    rows = []
    for m in glob.glob(f"{D}/metadata/node_*"):
        nid = int(m.rsplit("_", 1)[1]); i = msgpack.unpackb(open(m, "rb").read(), strict_map_key=False)
        d = i; i = d["info"]
        rows.append(dict(nid=nid, t=i["time"], exit=i.get("exit_reason"), method=i.get("method"),
                         nb=len(d.get("new_bytes") or {}), ms=round(1000 * i.get("performance", 0), 1)))
    rows.sort(key=lambda r: r["t"])
    seen = set(); seen_imp = set()
    pool = Pool(8)
    es = pool.imap(edges, [(f"{D}/uniqe/fuzz_{r['nid']:05d}.e", bs) for r in rows], chunksize=4)
    for r, e in zip(rows, es):
        r["rep"] = e is not None
        r["n_edges"] = len(e) if e else 0
        r["novel"] = len(e - seen) if e else 0
        if e: seen |= e
        if e and r["method"] == "import": seen_imp |= e
    pool.close(); pool.join()
    reg = [r for r in rows if r["exit"] == "regular"]
    mut = [r for r in reg if r["method"] != "import"]
    nb = np.array([r["nb"] for r in mut]); nv = np.array([r["novel"] for r in mut])
    big = sorted([r for r in mut if r["nb"] > 500], key=lambda r: -r["nb"])
    o = dict(total_edges=len(seen), import_edges=len(seen_imp), after_import=len(seen) - len(seen_imp),
             infuzz_mut=int(nb.sum()), replay_novel_mut=int(nv.sum()),
             spearman=float(np.corrcoef(np.argsort(np.argsort(nb)), np.argsort(np.argsort(nv)))[0, 1]),
             infuzz_big=int(sum(r["nb"] for r in big)), replay_big=int(sum(r["novel"] for r in big)),
             infuzz_small=int(nb[nb <= 500].sum()), replay_small=int(nv[nb <= 500].sum()),
             big=[{k: r[k] for k in ("nid", "nb", "novel", "n_edges", "ms")} for r in big])
    out[arm] = o
    print(arm, {k: v for k, v in o.items() if k != "big"})
    for b in o["big"]: print("   ", b)
    # keep edge sets for cross-arm comparison
    out[arm]["_set"] = seen; out[arm]["_imp"] = seen_imp
S = {a: out[a].pop("_set") for a in ARMS}; I = {a: out[a].pop("_imp") for a in ARMS}
for a in ARMS:
    oth = set().union(*[S[b] for b in ARMS if b != a])
    out[a]["unique_vs_others"] = len(S[a] - oth); out[a]["unique_noimp"] = len((S[a] - I[a]) - oth)
    print(a, "unique edges vs other two arms:", out[a]["unique_vs_others"], "(excl. own import-covered:", out[a]["unique_noimp"], ")")
json.dump(out, open(f"{R}/results/eval/why_rule_replay_edges_" + "_".join(ARMS) + ".json", "w"))
