#!/usr/bin/env python3
"""Map kafl-cov PT traces to ntoskrnl functions (per arm), handling per-worker KASLR bases.
Usage: cov_map.py ARM [ARM...]   (expects runs/cov/inputs/<arm>_s2/traces and runs/cov/<arm>_s2/work_Process-*/hprintf_*.log)
Writes results/cov_analysis/<arm>_rva.npy (covered RVAs) and func_cov.csv (per-function covered-address counts)."""
import sys, glob, re, os, lz4.frame, bisect, collections, numpy as np
R = "/home/hyunjung/work/Winkernel_RL"; OUT = f"{R}/results/cov_analysis"; SIZE = 0x1047000
funcs = []   # (start, end, name)
for l in open(f"{OUT}/funcs.csv"):
    n, a, b = l.strip().rsplit(",", 2); funcs.append((int(a, 16), int(b, 16), n))
funcs.sort(); starts = [f[0] for f in funcs]
def fname(rva):
    i = bisect.bisect_right(starts, rva) - 1
    return funcs[i][2] if i >= 0 and funcs[i][0] <= rva <= funcs[i][1] else None
from multiprocessing import Pool
def load_trace(t):
    try: txt = lz4.frame.open(t).read().decode()
    except Exception: return None
    u = set(txt.replace(",", "\n").split()); u.discard("ffffffffffffffff")
    return [int(x, 16) for x in u]
res = {}
for arm in sys.argv[1:]:
    bases = []
    for h in glob.glob(f"{R}/runs/cov/{arm}_s2/work_Process-*/hprintf_*.log"):
        m = re.search(r"range ntoskrnl.exe = ([0-9a-f]+)-", open(h, errors="ignore").read())
        if m: bases.append(int(m.group(1), 16))
    rvas = set(); ntr = 0; nfail = 0
    for t in glob.glob(f"{R}/runs/cov/inputs/{arm}_s2/uniq/*.u"):
        try: addrs = [int(x, 16) for x in open(t).read().split()]
        except Exception: nfail += 1; continue
        if not addrs: nfail += 1; continue
        kern = [a for a in addrs if a >= 0xffff800000000000]          # traces also contain user-mode IPs
        cnt = {b: sum(1 for a in kern if b <= a < b + SIZE) for b in bases}
        b = max(cnt, key=cnt.get) if cnt and max(cnt.values()) > 0 else None
        addrs = kern
        if b is None:
            # base not logged (worker restarted): infer it. ntoskrnl is 2 MB aligned; pick the candidate
            # base under which the most sampled addresses land inside known functions.
            samp = addrs[:400]; cands = {((a & ~0x1FFFFF) - k * 0x200000) for a in samp[:20] for k in range(9)}
            score = lambda c: sum(1 for a in samp if 0 <= a - c < SIZE and fname(a - c) is not None)
            b = max(cands, key=score)
            if score(b) < 0.9 * len(samp): continue
            if b not in bases: bases.append(b)
        rvas |= {a - b for a in addrs if b <= a < b + SIZE}; ntr += 1
    res[arm] = rvas
    np.save(f"{OUT}/{arm}_rva.npy", np.array(sorted(rvas), dtype=np.int64))
    print(f"{arm}: bases={[hex(b) for b in bases]} traces={ntr} fail={nfail} covered_addrs={len(rvas)}")
fc = {arm: collections.Counter(fname(r) for r in rv) for arm, rv in res.items()}
allf = set().union(*[set(c) for c in fc.values()]) - {None}
with open(f"{OUT}/func_cov.csv", "w") as f:
    f.write("function," + ",".join(res) + "\n")
    for fn in sorted(allf, key=lambda x: -max(fc[a][x] for a in res)):
        f.write(fn + "," + ",".join(str(fc[a][fn]) for a in res) + "\n")
print("functions covered:", {a: len(set(c) - {None}) for a, c in fc.items()})
