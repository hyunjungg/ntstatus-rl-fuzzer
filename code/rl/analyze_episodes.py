"""Direct evidence that a strategy uses per-call statuses (complements RQ4 coverage comparison).

  python -m kafl_fuzzer.rl.analyze_episodes W1 [W2 ...] [--json out.json]

From $W/rl/episodes_*.jsonl (step-level 'tgt' = [class_before, class_after]):
  1. P(op | target status class)   e.g. P(MUTATE_HANDLE | VAL_HANDLE) vs P(MUTATE_HANDLE | SUCCESS)
  2. repair rate: P(target status after != failure | target was failing before), per op and class
Classes are human reference classes, used here only for reporting.
"""
import argparse
import glob
import json
import os
from collections import Counter, defaultdict

FAIL = {"VAL_HANDLE", "VAL_POINTER", "VAL_LENGTH", "VAL_PARAM", "VAL_INFOCLASS", "OTHER", "NO_RETURN"}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("workdirs", nargs="+")
    ap.add_argument("--json", default=None)
    args = ap.parse_args(argv)
    op_by_cls = defaultdict(Counter)
    repair = defaultdict(lambda: [0, 0])  # (cls, op) -> [repaired, total]
    n_ep = 0
    for wd in args.workdirs:
        for p in glob.glob(os.path.join(wd, "rl", "episodes_*.jsonl")):
            for line in open(p):
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                n_ep += 1
                for op, tg in zip(e.get("ops", []), e.get("tgt", [])):
                    if not tg:
                        continue
                    before, after = tg
                    op_by_cls[before][op] += 1
                    if before in FAIL:
                        r = repair[(before, op)]
                        r[1] += 1
                        r[0] += 1 if (after is not None and after not in FAIL and after != "PAD") else 0
    out = {"episodes": n_ep,
           "p_op_given_class": {c: {o: n / sum(cnt.values()) for o, n in cnt.items()} for c, cnt in op_by_cls.items()},
           "n_given_class": {c: sum(cnt.values()) for c, cnt in op_by_cls.items()},
           "repair_rate": {"%s|%s" % k: {"rate": v[0] / v[1], "n": v[1]} for k, v in repair.items() if v[1]}}
    print("episodes:", n_ep)
    for c in sorted(op_by_cls, key=lambda c: -sum(op_by_cls[c].values())):
        tot = sum(op_by_cls[c].values())
        print("%-14s n=%-7d " % (c, tot) + "  ".join("%s=%.2f" % (o, n / tot) for o, n in op_by_cls[c].most_common()))
    print("repair rates (failing target -> non-failing after):")
    for k, v in sorted(out["repair_rate"].items(), key=lambda kv: -kv[1]["n"])[:20]:
        print("  %-30s %.3f (n=%d)" % (k, v["rate"], v["n"]))
    if args.json:
        json.dump(out, open(args.json, "w"), indent=1)


if __name__ == "__main__":
    main()
