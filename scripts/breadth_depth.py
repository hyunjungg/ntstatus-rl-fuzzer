#!/usr/bin/env python3
"""Exploratory (post-hoc): breadth vs depth of coverage per run.
For each corpus entry (time order) with new edges (new_bytes):
  BREADTH = entry introduces a syscall never seen in earlier corpus entries
  DEPTH   = all its syscalls already seen -> new edges reached inside known syscalls
Per-syscall attribution: new edges split equally over the entry's distinct syscalls.
Usage: breadth_depth.py RUN_DIR [RUN_DIR...]"""
import glob, json, os, sys
import msgpack, numpy as np
def run(rd):
    w = os.path.join(rd, "work"); ents = []
    for m in glob.glob(f"{w}/metadata/node_*"):
        d = msgpack.unpackb(open(m, "rb").read(), strict_map_key=False)
        nid = d["id"]; p = f"{w}/corpus/{d['info'].get('exit_reason','regular')}/payload_{nid:05d}"
        if not os.path.exists(p): continue
        try: names = {s["name"] for s in json.load(open(p))["syscalls"]}
        except Exception: continue
        ents.append((d["info"]["time"], len(d.get("new_bytes", {})), names))
    ents.sort(key=lambda x: x[0])
    seen = set(); br = dp = 0; per = {}
    for t, ne, names in ents:
        if ne == 0: continue
        if names - seen: br += ne
        else: dp += ne
        seen |= names
        for n in names: per[n] = per.get(n, 0) + ne / len(names)
    v = np.sort(np.array(list(per.values())))[::-1]
    tot = br + dp
    return dict(entries=len(ents), new_edges=tot, depth_frac=dp / max(tot, 1), syscalls_covered=len(per),
                top10_share=v[:10].sum() / max(v.sum(), 1), median_per_sys=float(np.median(v)) if len(v) else 0,
                p90_per_sys=float(np.percentile(v, 90)) if len(v) else 0)
for rd in sys.argv[1:]:
    r = run(rd)
    print(f"{rd.split('/eval/')[-1]:28} new_edges={r['new_edges']:6} depth={r['depth_frac']:.0%} syscalls={r['syscalls_covered']:3} "
          f"top10={r['top10_share']:.0%} median/sys={r['median_per_sys']:.0f} p90/sys={r['p90_per_sys']:.0f}")
