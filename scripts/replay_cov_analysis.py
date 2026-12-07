#!/usr/bin/env python3
"""Replay-based coverage (results/cov_replay/<tag>.npz from scripts/replay_batch.sh): for each run, the union of
ntoskrnl edges (RVA pairs) reached when its regular corpus is re-executed under Intel PT, as a function of the time
the input was found. Compared with the in-fuzzing metric (stats.csv edges). Streams one run at a time (low memory).
Output: results/eval/replay_cov.json"""
import glob, json, os, re, sys
import msgpack, numpy as np
R = "/home/hyunjung/work/Winkernel_RL"
OUT = f"{R}/results/eval/replay_cov.json"
res = json.load(open(OUT)) if os.path.exists(OUT) else {}
for z in sorted(glob.glob(f"{R}/results/cov_replay/*.npz")):
    tag = os.path.basename(z)[:-4]
    if tag in res and res[tag].get("mtime") == os.path.getmtime(z) and res[tag].get("version") == 2: continue
    grp, arm, s = re.match(r"(long|main)_(.+)_s(\d)$", tag).groups()
    rd = f"{R}/runs/{'eval_long' if grp == 'long' else 'eval/main'}/{arm}/seed{s}/work"
    ws = msgpack.unpackb(open(glob.glob(f"{rd}/worker_stats_*")[0], "rb").read(), strict_map_key=False)
    t0 = ws["start_time"]
    zz = np.load(z)
    rows = []
    for k in zz.files:
        if not k.startswith("n"): continue
        nid = int(k[1:]); i = msgpack.unpackb(open(f"{rd}/metadata/node_{nid:05d}", "rb").read(), strict_map_key=False)["info"]
        rows.append((i["time"] - t0, nid, i.get("method")))
    rows.sort()
    H = 3 if grp == "main" else 12
    seen = set(); seen_imp = set(); curve = []; marks = [900 * k for k in range(1, 4 * H + 1)]; mi = 0   # every 15 min
    for t, nid, meth in rows:
        while mi < len(marks) and t > marks[mi]: curve.append(len(seen)); mi += 1
        e = zz[f"n{nid}"].tolist(); seen.update(e)
        if meth == "import": seen_imp.update(e)
    while mi < len(marks): curve.append(len(seen)); mi += 1
    st = [l.split(";") for l in open(f"{rd}/stats.csv").read().split("\n")[1:] if l]
    fuzz_edges = int(st[-1][12])
    src = {e >> 32 for e in seen}
    res[tag] = dict(grp=grp, arm=arm, seed=int(s), mtime=os.path.getmtime(z), inputs=len(rows),
                    replay_edges=len(seen), import_edges=len(seen_imp), beyond_import=len(seen - seen_imp),
                    replay_blocks=len(src), curve=curve, auc=float(np.mean([len(seen_imp)] + curve)), fuzz_edges=fuzz_edges,
                    fuzz_auc=float(np.mean([int(r[12]) for r in st if int(r[0]) <= H * 3600])), version=2)
    print(f"{tag:22s} inputs {len(rows):5d} replay {len(seen):6d} (beyond seed import {len(seen - seen_imp):6d})  fuzz-stats {fuzz_edges:6d}", flush=True)
    json.dump(res, open(OUT, "w"), indent=1)

rng = np.random.default_rng(0)
def boot(a, b, B=20000):
    a, b = np.array(a, float), np.array(b, float)
    d = rng.choice(a, (B, len(a))).mean(1) - rng.choice(b, (B, len(b))).mean(1)
    return a.mean() - b.mean(), np.percentile(d, 2.5), np.percentile(d, 97.5)
for grp, ref in (("long", "rule"), ("main", "rule")):
    arms = sorted({v["arm"] for v in res.values() if v["grp"] == grp})
    if not arms: continue
    print(f"\n== {grp}")
    for key in ("replay_edges", "auc", "beyond_import", "fuzz_edges", "fuzz_auc"):
        V = {a: [v[key] for v in res.values() if v["grp"] == grp and v["arm"] == a] for a in arms}
        print(f"  {key}: " + "  ".join(f"{a} {np.mean(V[a]):.0f} (n={len(V[a])})" for a in arms))
        for a in arms:
            if a != ref and len(V[a]) > 1 and len(V[ref]) > 1:
                m, lo, hi = boot(V[ref], V[a]); print(f"     {ref}-{a}: {m:+.0f} [{lo:+.0f}, {hi:+.0f}]")
