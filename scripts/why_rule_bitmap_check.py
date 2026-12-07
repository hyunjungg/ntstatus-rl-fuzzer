#!/usr/bin/env python3
"""Map PT-replay edges back to kAFL bitmap indices of the original fuzzing run (libxdc hash:
idx = (mix(to) ^ (mix(from)>>1)) & (size-1) on absolute addresses, rebased to the fuzz-time ntoskrnl base),
then check, per corpus input, how many of its in-fuzz new_bytes indices are reproduced by its replay.
usage: why_rule_bitmap_check.py <arm> [nid ...]"""
import glob, re, sys, subprocess, random, json
import msgpack, numpy as np
R = "/home/hyunjung/work/Winkernel_RL"; SIZE = 0x1047000; BM = 262144; M64 = (1 << 64) - 1
arm = sys.argv[1]
def mix(v):
    v ^= v >> 31; return (v * 0x7fb5d329728ea185) & M64
def idx(a, b): return ((mix(b) ^ (mix(a) >> 1)) & 0xFFFFFFFF) & (BM - 1)
def base_from(txt):
    m = re.search(r"loaded range ntoskrnl.exe = ([0-9a-f]+)-", txt); return int(m.group(1), 16) if m else None
FB = base_from(open(f"{R}/runs/eval_long/{arm}/seed2/stdout.log", errors="ignore").read())
RB = sorted({base_from(open(h, errors="ignore").read()) for h in glob.glob(f"{R}/runs/cov/{arm}_s2*/**/hprintf_*.log", recursive=True)} - {None})
gb = np.fromfile(f"{R}/runs/eval_long/{arm}/seed2/work/bitmaps/main_normal_bitmap", dtype=np.uint8)
gset = set(np.nonzero(gb)[0].tolist())
D = f"{R}/runs/cov/inputs/{arm}_s2"
def replay_idx(nid):
    txt = subprocess.run(["lz4cat", f"{D}/traces/fuzz_{nid:05d}.lst.lz4"], capture_output=True, text=True).stdout
    pr = []
    for l in txt.split():
        a, _, b = l.partition(",")
        if a == "ffffffffffffffff" or not b: continue
        pr.append((int(a, 16), int(b, 16)))
    cnt = {B: sum(1 for a, _ in pr[:500] if B <= a < B + SIZE) for B in RB}
    B = max(cnt, key=cnt.get); off = FB - B
    return {idx(a + off, b + off) for a, b in set(pr) if B <= a < B + SIZE and B <= b < B + SIZE}
def meta(nid):
    return msgpack.unpackb(open(f"{D}/metadata/node_{nid:05d}", "rb").read(), strict_map_key=False)
print(f"fuzz base {FB:x}, replay bases {[hex(b) for b in RB]}, global bitmap set {len(gset)}")
nids = [int(x) for x in sys.argv[2:]]
if not nids:   # hash validation on random regular inputs
    allm = [int(m.rsplit('_', 1)[1]) for m in glob.glob(f"{D}/metadata/node_*")]
    random.seed(0); nids = random.sample(allm, 40)
res = []
for n in nids:
    d = meta(n); nb = set(int(k) for k in (d.get("new_bytes") or {}))
    ri = replay_idx(n)
    r = dict(nid=n, exit=d["info"]["exit_reason"], method=d["info"]["method"], replay_idx=len(ri),
             in_global=round(len(ri & gset) / max(len(ri), 1), 3), new_bytes=len(nb),
             new_bytes_reproduced=len(nb & ri))
    res.append(r); print(r)
json.dump(res, open(f"{R}/results/eval/why_rule_bitmap_{arm}_{'val' if len(sys.argv)<3 else 'big'}.json", "w"))
