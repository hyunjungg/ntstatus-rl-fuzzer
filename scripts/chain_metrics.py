#!/usr/bin/env python3
"""S1/S2 (research log 2026-11-24): valid producer->consumer chains in a run's final corpus.
Usage: chain_metrics.py RUN_DIR [...]   (kAFL venv python)"""
import glob, json, os, sys
import msgpack
def chains_of(prog, statuses):
    sc = prog["syscalls"]
    ok = {s[0]: (s[1] == "nt" and s[2] is not None and (s[2] & 0xC0000000) == 0) for s in statuses}
    # handle ids: count out-resources (kind rsc anywhere in args) in call order
    owner = {}; cnt = 0
    def walk(a, f):
        if isinstance(a, dict):
            f(a)
            for v in a.values(): walk(v, f)
        elif isinstance(a, list):
            for v in a: walk(v, f)
    out = set()
    for j, c in enumerate(sc, 1):
        refs = []
        walk({k: v for k, v in c.items() if k.startswith("arg")},
             lambda d: refs.append(d["id"]) if d.get("kind") == "retval" and not d.get("isPseudo") and d.get("id") is not None else None)
        for r in refs:
            p = owner.get(r)
            if p and ok.get(p) and ok.get(j):
                out.add((sc[p - 1]["name"], c["name"]))
        n_out = []
        walk({k: v for k, v in c.items() if k.startswith("arg")}, lambda d: n_out.append(1) if d.get("kind") == "rsc" else None)
        for _ in n_out:
            cnt += 1; owner[cnt] = j
    return out
def run(rd):
    w = os.path.join(rd, "work"); allc = set(); with_chain = total = 0
    for m in glob.glob(f"{w}/metadata/node_*"):
        d = msgpack.unpackb(open(m, "rb").read(), strict_map_key=False)
        p = f"{w}/corpus/{d['info'].get('exit_reason','regular')}/payload_{d['id']:05d}"
        st = d["info"].get("statuses") or []
        if not os.path.exists(p): continue
        try: prog = json.load(open(p))
        except Exception: continue
        total += 1
        c = chains_of(prog, st)
        if c: with_chain += 1; allc |= c
    return len(allc), with_chain / max(total, 1), total
if __name__ == "__main__":
    for rd in sys.argv[1:]:
        n, frac, tot = run(rd)
        print(f"{rd.split('/runs/')[-1]:40} S1 valid chains={n:4d}  S2 chain-input frac={frac:.3f}  (corpus {tot})")
