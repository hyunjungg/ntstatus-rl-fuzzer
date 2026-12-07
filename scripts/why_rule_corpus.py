#!/usr/bin/env python3
"""Corpus-level attribution of new coverage (3h main eval): which syscalls did each arm's new corpus entries
change (vs their parent), how much new bitmap did they bring, when, and with which exit reason.
Output: results/eval/why_rule_corpus.json"""
import glob, json, os, sys, collections
import msgpack
from multiprocessing import Pool

E = "/home/hyunjung/work/Winkernel_RL/runs/" + (sys.argv[1] if len(sys.argv) > 1 else "eval/main")
ARMS = ["rule", "random", "ppo", "ppo_res", "sac", "a2c"]


def load_payload(work, nid):
    for ex in ("regular", "timeout", "kasan", "crash"):
        p = f"{work}/corpus/{ex}/payload_{nid:05d}"
        if os.path.exists(p):
            try:
                return json.load(open(p))
            except Exception:
                return None
    return None


def call_key(c):
    c = dict(c); c.pop("idx", None)
    return json.dumps(c, sort_keys=True)


def one(rd):
    arm, seed = rd.split("/")[-2], rd.split("/")[-1]
    work = f"{rd}/work"
    meta = {}
    for m in glob.glob(f"{work}/metadata/node_*"):
        try:
            d = msgpack.unpackb(open(m, "rb").read(), strict_map_key=False)
        except Exception:
            continue
        meta[int(m.rsplit("_", 1)[1])] = d
    t0 = min(d["info"]["time"] for d in meta.values())
    out = dict(arm=arm, seed=seed, sys_new=collections.Counter(), sys_new15=collections.Counter(), sys_cnt=collections.Counter(),
               sys_calls=collections.Counter(), new_by_st=collections.Counter(), sys_status=collections.Counter(), sys_ok=collections.Counter(), reg_bin=[0] * 12, exit_new=collections.Counter(), method_new=collections.Counter(), bin_new=[0] * 12, n=0)
    cache = {}
    def calls(nid):
        if nid not in cache:
            p = load_payload(work, nid); cache[nid] = [(c["name"].split("!")[-1], call_key(c)) for c in (p or {}).get("syscalls", [])]
        return cache[nid]
    for nid, d in meta.items():
        i = d["info"]; nb = len(d.get("new_bytes") or {})
        out["n"] += 1
        out["exit_new"][i.get("exit_reason", "?")] += nb
        out["method_new"][i.get("method", "?")] += nb
        b = min(int((i["time"] - t0) // 900), 11); out["bin_new"][b] += nb
        if i.get("exit_reason") == "regular": out["reg_bin"][b] += nb
        if i.get("method") == "import" or i.get("exit_reason") != "regular":
            continue   # main metric (stats.csv edges) = new bytes of regular nodes only
        st = {e[0]: e[2] for e in (i.get("statuses") or [])}
        for c in (load_payload(work, nid) or {}).get("syscalls", []):
            n = c["name"].split("!")[-1]; v = st.get(c.get("idx"))
            out["sys_calls"][n] += 1
            if v is not None: out["sys_status"]["%s|%08x" % (n, v & 0xffffffff)] += 1
            if v is not None and v >= 0 and (v & 0xC0000000) == 0: out["sys_ok"][n] += 1
        cur = calls(nid); par = set(k for _, k in calls(i.get("parent", 0))) if i.get("parent") else set()
        changed = [n for n, k in cur if k not in par] or [n for n, _ in cur]
        ch_idx = [j + 1 for j, (n, k) in enumerate(cur) if k not in par]
        sv = [st.get(j) for j in ch_idx]
        okc = [v is not None and v >= 0 and (v & 0xC0000000) == 0 for v in sv]
        kind = "none" if not sv or all(v is None for v in sv) else ("ok" if any(okc) else "fail")
        out["new_by_st"][kind] += nb
        for n in set(changed):
            out["sys_new"][n] += nb / len(set(changed)); out["sys_cnt"][n] += 1
            if i["time"] - t0 < 900:
                out["sys_new15"][n] += nb / len(set(changed))
    for k in ("sys_new", "sys_new15", "sys_cnt", "exit_new", "method_new", "sys_calls", "sys_ok", "new_by_st", "sys_status"):
        out[k] = dict(out[k])
    return out


if __name__ == "__main__":
    rds = sorted(d for a in ARMS for d in glob.glob(f"{E}/{a}/seed[0-9]") if os.path.exists(f"{d}/DONE"))
    with Pool(12) as p:
        res = p.map(one, rds)
    json.dump(res, open("/home/hyunjung/work/Winkernel_RL/results/eval/why_rule_corpus_" + E.rstrip("/").split("/")[-1] + ".json", "w"))
    print(len(res))
