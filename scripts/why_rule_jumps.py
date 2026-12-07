#!/usr/bin/env python3
"""How concentrated is each arm's mutation-found regular coverage, and do the big jumps come from
programs with system-wide side effects (time/timer/thread/process-state calls)?
Usage: why_rule_jumps.py [runs subdir=eval/main] -> results/eval/why_rule_jumps_<name>.json"""
import glob, json, os, sys, collections
import msgpack, numpy as np
from multiprocessing import Pool
E = "/home/hyunjung/work/Winkernel_RL/runs/" + (sys.argv[1] if len(sys.argv) > 1 else "eval/main")
G = {"NtSetSystemTime", "NtSetTimerResolution", "NtCreateThreadEx", "NtCreateThread", "NtResumeThread", "NtAlertResumeThread",
     "NtWaitForSingleObject", "NtWaitForMultipleObjects", "NtDelayExecution", "NtCreateProcessStateChange",
     "NtCreateThreadStateChange", "NtSetSystemInformation", "NtYieldExecution", "NtSetInformationThread", "NtSuspendThread",
     "NtSetHighWaitLowEventPair", "NtSetDefaultLocale", "NtSetSystemPowerState", "NtPowerInformation"}

def one(rd):
    w = f"{rd}/work"; rows = []
    for f in glob.glob(f"{w}/metadata/node_*"):
        try: d = msgpack.unpackb(open(f, "rb").read(), strict_map_key=False)
        except Exception: continue
        i = d["info"]
        if i.get("exit_reason") != "regular" or i.get("method") == "import": continue
        p = f"{w}/corpus/regular/payload_{int(f[-5:]):05d}"
        try: names = [c["name"].split("!")[-1] for c in json.load(open(p))["syscalls"]]
        except Exception: names = []
        st = {e[0]: e[2] for e in (i.get("statuses") or [])}
        gok = any(n in G and (st.get(k + 1, -1) >= 0 and (st.get(k + 1) & 0xC0000000) == 0) for k, n in enumerate(names))
        rows.append((len(d.get("new_bytes") or {}), gok, i.get("performance", 0)))
    nb = np.array([r[0] for r in rows]); g = np.array([r[1] for r in rows]); perf = np.array([r[2] for r in rows])
    o = np.argsort(-nb); tot = max(nb.sum(), 1)
    return dict(run=rd.split("runs/")[1], arm=rd.split("/")[-2], total=int(nb.sum()), n=len(nb),
                top20=float(nb[o[:20]].sum() / tot), top1pct=float(nb[o[:max(1, len(nb) // 100)]].sum() / tot),
                g_share_edges=float(nb[g].sum() / tot), g_share_nodes=float(g.mean()) if len(g) else 0,
                g_top20=float(g[o[:20]].mean()) if len(g) else 0, small=int(nb[nb <= 50].sum()), big=int(nb[nb > 500].sum()),
                perf_top20_ms=float(np.median(perf[o[:20]]) * 1000) if len(perf) else 0, perf_all_ms=float(np.median(perf) * 1000) if len(perf) else 0)

if __name__ == "__main__":
    rds = sorted(d for d in glob.glob(f"{E}/*/seed[0-9]") if os.path.exists(f"{d}/DONE") and d.split("/")[-2] in ("rule", "random", "ppo", "ppo_res", "sac", "a2c"))
    with Pool(12) as p: res = p.map(one, rds)
    json.dump(res, open(f"/home/hyunjung/work/Winkernel_RL/results/eval/why_rule_jumps_{E.rstrip('/').split('/')[-1]}.json", "w"))
    A = collections.defaultdict(list)
    for r in res: A[r["arm"]].append(r)
    for a, L in A.items():
        m = lambda k: np.mean([r[k] for r in L])
        print(f"{a:8s} mut-edges {m('total')/1e3:.1f}k nodes {m('n'):.0f} | top20 nodes {100*m('top20'):.0f}% top1% {100*m('top1pct'):.0f}% | "
              f">500/node {m('big')/1e3:.1f}k  <=50/node {m('small')/1e3:.1f}k | side-effect progs: {100*m('g_share_nodes'):.0f}% of nodes, "
              f"{100*m('g_share_edges'):.0f}% of edges, {100*m('g_top20'):.0f}% of top20 | ms top20 {m('perf_top20_ms'):.1f} vs all {m('perf_all_ms'):.1f}")
