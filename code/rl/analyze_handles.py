"""Handle producer -> consumer compatibility from corpus programs (pilot report item, 2026-11-22).

  python -m kafl_fuzzer.rl.analyze_handles --runs W1 W2 W3 --type-json T --out results/pilot/handle_pairs.md

Question: the 22621 type.json types every resource as "Any", so "which producer fits which
consumer" is unknown a priori. Can the consumer's status code teach it?

Data: corpus payloads (programs incl. bound handle ids) joined with node metadata info.statuses
(per-call status of the execution that admitted the node). Only coverage-increasing inputs are in
the corpus -> biased sample; stated in the report.
For every consumer call whose input handle is bound (non-pseudo) to an earlier producer call, the
outcome of the consumer is classified as SUCCESS / INVALID_HANDLE / OBJECT_TYPE_MISMATCH / other,
split by whether the producer itself succeeded.
"""
import argparse
import glob
import json
import math
import os
from collections import Counter, defaultdict

import msgpack

from kafl_fuzzer.worker.syscall_manager import SyscallManager
from kafl_fuzzer.worker.mutation_manager import Prog
from kafl_fuzzer.rl.features import handle_dependencies
from kafl_fuzzer.rl.status import nt_success

INVALID_HANDLE = 0xC0000008
TYPE_MISMATCH = 0xC0000024


def outcome(v):
    if v is None:
        return "NO_RETURN"
    if nt_success(v):
        return "SUCCESS"
    if v == INVALID_HANDLE:
        return "INVALID_HANDLE"
    if v == TYPE_MISMATCH:
        return "OBJECT_TYPE_MISMATCH"
    return "OTHER_FAIL"


def iter_nodes(workdir):
    for mf in glob.glob(os.path.join(workdir, "metadata", "node_*")):
        try:
            m = msgpack.unpackb(open(mf, "rb").read(), strict_map_key=False)
        except Exception:
            continue
        sts = m.get("info", {}).get("statuses")
        if not sts:
            continue
        pf = os.path.join(workdir, "corpus", m["info"]["exit_reason"], "payload_%05d" % m["id"])
        if not os.path.exists(pf):
            continue
        try:
            tc = json.loads(open(pf, "rb").read())
        except ValueError:
            continue
        yield tc, sts


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--type-json", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-pair", type=int, default=5)
    args = ap.parse_args(argv)
    SyscallManager.get_instance(args.type_json)

    pair = defaultdict(Counter)       # (producer, consumer) -> outcome counts (producer succeeded)
    by_prod_ok = Counter()            # (producer ok?, outcome)
    unbound_handle_consumers = Counter()
    n_nodes = n_cons = 0
    for run in args.runs:
        for tc, sts in iter_nodes(os.path.join(run, "work") if os.path.isdir(os.path.join(run, "work")) else run):
            try:
                p = Prog().to_prog_from(tc)
            except KeyError:
                continue
            n_nodes += 1
            st = {e[0]: (e[1], None if e[2] < 0 else e[2]) for e in sts}
            prod, _ = handle_dependencies(p)
            for j, sc in enumerate(p.syscalls):
                s = st.get(j + 1)
                if s is None or s[0] != "nt" or not prod[j]:
                    continue
                pj = max(prod[j])
                ps = st.get(pj + 1)
                p_ok = ps is not None and ps[0] == "nt" and ps[1] is not None and nt_success(ps[1])
                o = outcome(s[1])
                by_prod_ok[(p_ok, o)] += 1
                n_cons += 1
                if p_ok:
                    pair[(p.syscalls[pj].name, sc.name)][o] += 1

    L = ["# 핸들 생산자 → 소비자 호환성 (corpus 기반, 자동 생성: `rl/analyze_handles.py`)\n",
         "입력: " + ", ".join("`%s`" % r for r in args.runs) +
         ". corpus(커버리지를 늘린 입력만) + 노드 metadata 상태 → **편향된 표본**.\n",
         "노드 %d개, 생산자에 바인딩된 핸들을 받는 NT 소비자 호출 %d개.\n" % (n_nodes, n_cons),
         "## 소비자 결과 × 생산자 성공 여부\n", "| 생산자 성공 | SUCCESS | INVALID_HANDLE | OBJECT_TYPE_MISMATCH | OTHER_FAIL | NO_RETURN | n |",
         "|---|---|---|---|---|---|---|"]
    outs = ["SUCCESS", "INVALID_HANDLE", "OBJECT_TYPE_MISMATCH", "OTHER_FAIL", "NO_RETURN"]
    for ok in (True, False):
        n = sum(by_prod_ok[(ok, o)] for o in outs)
        L.append("| %s | " % ("예" if ok else "아니오") + " | ".join("%.1f%%" % (100 * by_prod_ok[(ok, o)] / n) if n else "-" for o in outs) + " | %d |" % n)

    good = {k: v for k, v in pair.items() if sum(v.values()) >= args.min_pair}
    L.append("\n## (생산자, 소비자) 쌍별 결과 — 생산자가 성공한 경우만, n ≥ %d (%d쌍)\n" % (args.min_pair, len(good)))
    L.append("| 생산자 | 소비자 | n | SUCCESS | INVALID_HANDLE | TYPE_MISMATCH | OTHER |")
    L.append("|---|---|---|---|---|---|---|")
    for (pn, cn), c in sorted(good.items(), key=lambda kv: -sum(kv[1].values()))[:40]:
        n = sum(c.values())
        L.append("| %s | %s | %d | %.0f%% | %.0f%% | %.0f%% | %.0f%% |" % (pn.split("!")[-1], cn.split("!")[-1], n,
                 100 * c["SUCCESS"] / n, 100 * c["INVALID_HANDLE"] / n, 100 * c["OBJECT_TYPE_MISMATCH"] / n,
                 100 * (c["OTHER_FAIL"] + c["NO_RETURN"]) / n))
    # how much does the pair identity explain the outcome? (outcome entropy vs conditional entropy)
    tot = Counter()
    for c in good.values():
        tot.update(c)
    def H(c):
        n = sum(c.values())
        return -sum(v / n * math.log2(v / n) for v in c.values() if v) if n else 0.0
    N = sum(tot.values())
    if N:
        Hc = sum(sum(c.values()) / N * H(c) for c in good.values())
        L.append("\n결과 엔트로피 H(outcome) = %.3f bit, 쌍을 알 때 H(outcome | pair) = %.3f bit → 쌍 정보가 줄이는 불확실성 %.1f%%." %
                 (H(tot), Hc, 100 * (1 - Hc / H(tot)) if H(tot) else 0))
        tm_pairs = sum(1 for c in good.values() if c["OBJECT_TYPE_MISMATCH"])
        L.append("OBJECT_TYPE_MISMATCH가 한 번이라도 나온 쌍: %d / %d." % (tm_pairs, len(good)))
    L.append("\n해석 주의: 생산자 실패 시 소비자 INVALID_HANDLE은 전파 실패(호환성 정보 아님)이므로 쌍 표에서 제외했다.")
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    open(args.out, "w").write("\n".join(L) + "\n")
    print("\n".join(L[:12]))


if __name__ == "__main__":
    main()
