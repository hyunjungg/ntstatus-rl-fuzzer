#!/usr/bin/env python3
"""Summarize kAFL run directories (created by run_kafl.sh) as markdown.

  summarize_run.py RUN_DIR [RUN_DIR ...] [--out file.md]

Per run: throughput, final edges/paths/crashes (stats.csv), per-syscall status mix
(status_log), and for RL arms: episode/op statistics, reward, program-length drift
(reward-hacking watch), and learner diagnostics (train_log.csv) when present.
Run with the kAFL venv python (needs kafl_fuzzer importable).
"""
import argparse
import csv
import glob
import json
import os
import statistics as st
import sys
from collections import Counter

from kafl_fuzzer.worker.ntstatus import iter_status_log
from kafl_fuzzer.rl.status import human_class, nt_success, VAL_CLASSES


def stats_csv(path):
    rows = []
    with open(path) as f:
        hdr = [h.strip("# ").strip() for h in f.readline().split(";")]
        for line in f:
            vals = line.strip().split(";")
            if len(vals) == len(hdr):
                rows.append(dict(zip(hdr, vals)))
    return rows


def summarize(run):
    w = os.path.join(run, "work")
    out = {"run": run}
    info = {}
    if os.path.exists(os.path.join(run, "run_info.txt")):
        for line in open(os.path.join(run, "run_info.txt")):
            if ":" in line:
                k, v = line.split(":", 1)
                info[k.strip()] = v.strip()
    out["info"] = info
    sc = os.path.join(w, "stats.csv")
    if os.path.exists(sc):
        rows = stats_csv(sc)
        if rows:
            last = rows[-1]
            secs = int(last["secs"])
            out.update(secs=secs, execs=int(last["exec"]), edges=int(last["edges"]), paths=int(last["paths"]),
                       crash=int(last["crash"]), kasan=int(last["kasan"]), timeout=int(last["tmout"]),
                       exec_per_sec=int(last["exec"]) / max(secs, 1))
    # status log
    cls = Counter(); n_exec = 0; calls = 0; win32k = 0; nr = 0; plen = []
    for p in glob.glob(os.path.join(w, "status_log", "*.bin.lz4")):
        for h, sts in iter_status_log(p):
            n_exec += 1; plen.append(h["n_prog"])
            for s in sts:
                calls += 1
                if s.table == 1:
                    win32k += 1
                elif s.value is None:
                    nr += 1
                else:
                    cls[human_class(s.value)] += 1
    nt = sum(cls.values())
    out["status"] = {"logged_execs": n_exec, "calls": calls, "win32k": win32k, "no_return": nr, "nt_returned": nt,
                     "success_frac": cls["SUCCESS"] / nt if nt else None,
                     "val_frac": sum(cls[k] for k in VAL_CLASSES) / nt if nt else None,
                     "valid_call_ratio": 1 - sum(cls[k] for k in VAL_CLASSES) / nt if nt else None,
                     "mean_prog_len": st.mean(plen) if plen else None}
    # episodes
    eps = []
    for p in glob.glob(os.path.join(w, "rl", "episodes_*.jsonl")):
        for line in open(p):
            try:
                eps.append(json.loads(line))
            except ValueError:
                pass
    if eps:
        ops = Counter(o for e in eps for o in e["ops"])
        steps = sum(len(e["ops"]) for e in eps)
        rew = [r for e in eps for r in e["r"]]
        k = max(1, len(eps) // 5)
        out["episodes"] = {
            "n": len(eps), "steps": steps,
            "op_frac": {o: c / steps for o, c in ops.most_common()},
            "noop_frac": sum(e["noop"] for e in eps) / max(steps, 1),
            "terminated_frac": sum(1 for e in eps if e["terminated"]) / len(eps),
            "mean_step_reward": st.mean(rew) if rew else None,
            "cov_local_sum": sum(sum(e["cov_local"]) for e in eps),
            "cov_global_sum": sum(sum(e["cov_global"]) for e in eps),
            "cands_mean": st.mean([c for e in eps for c in e["n_cands"]]) if steps else None,
            "cands_capped_frac": sum(1 for e in eps for c in e["n_cands"] if c > 64) / max(steps, 1),
            "len_end_first20pct": st.mean([e["len_end"] for e in eps[:k]]),
            "len_end_last20pct": st.mean([e["len_end"] for e in eps[-k:]]),
            "secs_per_episode": st.mean([e["secs"] for e in eps]),
        }
    tl = os.path.join(w, "rl", "train_log.csv")
    if os.path.exists(tl):
        rows = list(csv.DictReader(open(tl)))
        if rows:
            out["learner"] = {"updates": len(rows), "last": {k: rows[-1][k] for k in
                              ("version", "total_steps", "entropy", "approx_kl", "clipfrac", "vloss",
                               "explained_var", "mean_ep_reward", "staleness_mean")}}
    return out


def fmt(x, p=3):
    if x is None:
        return "-"
    if isinstance(x, float):
        return ("%." + str(p) + "f") % x
    return str(x)


def to_md(summaries):
    L = ["| run | strategy | secs | execs | exec/s | edges | paths | crash/kasan/tmout | NT success | valid-call ratio | mean prog len |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in summaries:
        strat = next((t.split()[1] for t in s["info"].get("cmd", "").split("--")[1:] if t.startswith("mutation-strategy")), "?")
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s/%s/%s | %s | %s | %s |" % (
            os.path.basename(s["run"].rstrip("/")), strat, s.get("secs"), s.get("execs"), fmt(s.get("exec_per_sec"), 1),
            s.get("edges"), s.get("paths"), s.get("crash"), s.get("kasan"), s.get("timeout"),
            fmt(s["status"]["success_frac"]), fmt(s["status"]["valid_call_ratio"]), fmt(s["status"]["mean_prog_len"], 1)))
    for s in summaries:
        e = s.get("episodes")
        if e:
            L.append("\n### %s — episodes" % s["run"])
            L.append("- episodes %d, steps %d, s/episode %.2f, no-op %.1f%%, terminated %.1f%%" %
                     (e["n"], e["steps"], e["secs_per_episode"], 100 * e["noop_frac"], 100 * e["terminated_frac"]))
            L.append("- op mix: " + ", ".join("%s %.1f%%" % (o, 100 * f) for o, f in e["op_frac"].items()))
            L.append("- mean step reward %s, Σcov_local %d, Σcov_global %d, candidates mean %s (capped %.1f%%)" %
                     (fmt(e["mean_step_reward"]), e["cov_local_sum"], e["cov_global_sum"], fmt(e["cands_mean"], 1),
                      100 * e["cands_capped_frac"]))
            L.append("- program length at episode end: first 20%% %.1f → last 20%% %.1f (reward-hacking watch)" %
                     (e["len_end_first20pct"], e["len_end_last20pct"]))
        if s.get("learner"):
            L.append("- learner: %s" % json.dumps(s["learner"]))
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    S = [summarize(r) for r in a.runs]
    md = to_md(S)
    print(md)
    if a.out:
        open(a.out, "w").write(md)
    if a.json:
        json.dump(S, open(a.json, "w"), indent=1)
