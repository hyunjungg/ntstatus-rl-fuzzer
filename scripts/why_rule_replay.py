#!/usr/bin/env python3
"""Per-input PT replay analysis (12h eval, seed 2): does each corpus input's in-fuzzing coverage gain
(metadata new_bytes) show up when the input is re-executed under PT (runs/cov/inputs/<arm>_s2/uniq/fuzz_NNNNN.u)?
Which kernel functions did the big jumps open, and does any other arm reach them?
Output: results/eval/why_rule_replay.json + printed tables."""
import glob, json, os, re, bisect, collections
import msgpack, numpy as np

R = "/home/hyunjung/work/Winkernel_RL"; CA = f"{R}/results/cov_analysis"; SIZE = 0x1047000
ARMS = ["rule", "ppo_res", "random"]
funcs = []
for l in open(f"{CA}/funcs.csv"):
    n, a, b = l.strip().rsplit(",", 2); funcs.append((int(a, 16), int(b, 16), n))
funcs.sort(); starts = [f[0] for f in funcs]


def fname(rva):
    i = bisect.bisect_right(starts, rva) - 1
    return funcs[i][2] if i >= 0 and funcs[i][0] <= rva <= funcs[i][1] else None


def bases_of(arm):
    out = []
    for h in glob.glob(f"{R}/runs/cov/{arm}_s2*/**/hprintf_*.log", recursive=True):
        m = re.search(r"range ntoskrnl.exe = ([0-9a-f]+)-", open(h, errors="ignore").read())
        if m: out.append(int(m.group(1), 16))
    return out


def rvas_of(path, bases):
    try: addrs = [int(x, 16) for x in open(path).read().split()]
    except Exception: return None
    kern = [a for a in addrs if a >= 0xffff800000000000]
    if not kern: return None
    cnt = {b: sum(1 for a in kern[:500] if b <= a < b + SIZE) for b in bases}
    b = max(cnt, key=cnt.get) if cnt and max(cnt.values()) > 0 else None
    if b is None:
        samp = kern[:400]; cands = {((a & ~0x1FFFFF) - k * 0x200000) for a in samp[:20] for k in range(9)}
        score = lambda c: sum(1 for a in samp if 0 <= a - c < SIZE and fname(a - c) is not None)
        b = max(cands, key=score)
        if score(b) < 0.9 * len(samp): return None
        bases.append(b)
    return {a - b for a in kern if b <= a < b + SIZE}


def program(work, nid):
    for ex in ("regular", "kasan", "crash", "timeout"):
        p = f"{work}/corpus/{ex}/payload_{nid:05d}"
        if os.path.exists(p):
            try: return [c["name"].split("!")[-1] for c in json.load(open(p))["syscalls"]]
            except Exception: return []
    return []


data = {}
for arm in ARMS:
    D = f"{R}/runs/cov/inputs/{arm}_s2"; bases = bases_of(arm)
    rows = []
    for m in glob.glob(f"{D}/metadata/node_*"):
        nid = int(m.rsplit("_", 1)[1])
        try: d = msgpack.unpackb(open(m, "rb").read(), strict_map_key=False)
        except Exception: continue
        i = d["info"]
        rv = rvas_of(f"{D}/uniq/fuzz_{nid:05d}.u", bases) if os.path.exists(f"{D}/uniq/fuzz_{nid:05d}.u") else None
        rows.append(dict(nid=nid, t=i["time"], exit=i.get("exit_reason"), method=i.get("method"), nb=len(d.get("new_bytes") or {}),
                         perf=i.get("performance", 0), rv=rv, prog=program(D, nid)))
    rows.sort(key=lambda r: r["t"])
    seen = set()
    for r in rows:
        if r["rv"] is None: r["novel"] = None; continue
        nov = r["rv"] - seen; r["novel"] = nov; seen |= r["rv"]
    data[arm] = dict(rows=rows, all=seen)
    print(f"{arm}: inputs {len(rows)} replayed {sum(r['rv'] is not None for r in rows)} addrs {len(seen)}")

allarms = {a: data[a]["all"] for a in ARMS}
out = {}
for arm in ARMS:
    rows = [r for r in data[arm]["rows"] if r["exit"] == "regular"]
    others = set().union(*[allarms[b] for b in ARMS if b != arm])
    nb = np.array([r["nb"] for r in rows]); rep = np.array([r["rv"] is not None for r in rows])
    big = [r for r in rows if r["nb"] > 500 and r["method"] != "import"]
    tot_nb = nb.sum()
    # in-fuzzing gain of inputs that could / could not be replayed
    o = dict(regular=len(rows), replay_rate=float(rep.mean()), nb_total=int(tot_nb), nb_replayed=int(nb[rep].sum()),
             nb_not_replayed=int(nb[~rep].sum()), n_big=len(big), big_nb=int(sum(r["nb"] for r in big)),
             big_replayed=sum(r["rv"] is not None for r in big))
    # for replayed big inputs: novel addrs at replay, how many unique to this arm
    det = []
    for r in sorted(big, key=lambda r: -r["nb"]):
        if r["rv"] is None:
            det.append(dict(nid=r["nid"], nb=r["nb"], replay=False, ms=round(r["perf"] * 1000, 1), prog=r["prog"])); continue
        nov = r["novel"]; uniq = nov - others
        fc = collections.Counter(fname(a) for a in nov); fu = collections.Counter(fname(a) for a in uniq)
        det.append(dict(nid=r["nid"], nb=r["nb"], replay=True, ms=round(r["perf"] * 1000, 1), novel=len(nov), uniq=len(uniq),
                        top_novel=fc.most_common(6), top_uniq=fu.most_common(6), prog=r["prog"]))
    o["big"] = det
    # arm-unique addresses: which inputs first covered them
    uniq_all = data[arm]["all"] - others
    first = collections.Counter()
    for r in data[arm]["rows"]:
        if r["novel"]: first[(r["nid"], r["exit"], r["method"])] += len(r["novel"] & uniq_all)
    o["uniq_total"] = len(uniq_all)
    o["uniq_top_inputs"] = [(k[0], k[1], k[2], v) for k, v in first.most_common(10)]
    o["uniq_funcs"] = collections.Counter(fname(a) for a in uniq_all).most_common(25)
    out[arm] = o
json.dump(out, open(f"{R}/results/eval/why_rule_replay.json", "w"), default=list)
for arm, o in out.items():
    print(f"\n===== {arm}: regular {o['regular']} replayed {100*o['replay_rate']:.0f}% | in-fuzz gain {o['nb_total']} = replayed inputs {o['nb_replayed']} + NOT replayed {o['nb_not_replayed']}")
    print(f"  big jumps (>500): {o['n_big']} inputs, {o['big_nb']} edges, replayed {o['big_replayed']}")
    for b in o["big"][:8]:
        if b["replay"]:
            print(f"   #{b['nid']} +{b['nb']} {b['ms']}ms replay novel addrs {b['novel']} (unique to arm {b['uniq']}) top {b['top_novel'][:4]}")
        else:
            print(f"   #{b['nid']} +{b['nb']} {b['ms']}ms NOT REPLAYED")
        print(f"        prog: {b['prog'][:10]}")
    print(f"  arm-unique addrs {o['uniq_total']}; first covered by {o['uniq_top_inputs'][:5]}")
    print(f"  arm-unique funcs {o['uniq_funcs'][:12]}")
