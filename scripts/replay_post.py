#!/usr/bin/env python3
"""Post-process one kafl cov replay: per input, unique ntoskrnl edges as RVA pairs (src<<32|dst), normalized by the
KASLR base of the VM that traced it (hprintf logs). Writes results/cov_replay/<tag>.npz and returns.
  replay_post.py <tag> <input_dir> <out_dir>"""
import glob, os, re, sys
from multiprocessing import Pool
import lz4.frame, numpy as np
SIZE = 0x1047000
tag, IN, OUT = sys.argv[1:4]
bases = sorted({int(m.group(1), 16) for h in glob.glob(f"{OUT}/**/hprintf_*.log", recursive=True)
                for m in [re.search(r"range ntoskrnl.exe = ([0-9a-f]+)-", open(h, errors="ignore").read())] if m})
assert bases, "no ntoskrnl base in hprintf logs"

def one(path):
    nid = int(os.path.basename(path)[5:10])
    try: lines = open(path, "rb").read().split()   # already unique (replay_decode.sh)
    except Exception: return nid, None
    pr = []
    for l in lines:
        a, _, b = l.partition(b",")
        if not b or a == b"ffffffffffffffff": continue
        try: pr.append((int(a, 16), int(b, 16)))
        except ValueError: continue   # truncated/garbled line (ptdump output cut off, NUL bytes)
    if not pr: return nid, None
    cnt = {B: sum(1 for a, _ in pr[:500] if B <= a < B + SIZE) for B in bases}
    B = max(cnt, key=cnt.get)
    if cnt[B] < 0.9 * min(len(pr), 500): return nid, None   # unknown base: never guess
    e = np.array(sorted(((a - B) << 32) | (b - B) for a, b in pr if B <= a < B + SIZE and B <= b < B + SIZE), dtype=np.uint64)
    return nid, e

if __name__ == "__main__":
    files = sorted(glob.glob(f"{IN}/traces/fuzz_*.e"))
    with Pool(6) as p:
        res = p.map(one, files, chunksize=16)
    ok = {f"n{n}": e for n, e in res if e is not None}
    np.savez_compressed(f"/home/hyunjung/work/Winkernel_RL/results/cov_replay/{tag}.npz", bases=np.array(bases, dtype=np.uint64), **ok)
    n_in = len(glob.glob(f"{IN}/corpus/regular/*"))
    print(f"POST {tag}: inputs {n_in} traces {len(files)} parsed {len(ok)} union_edges {len(set().union(*[set(e.tolist()) for e in ok.values()]))}")
