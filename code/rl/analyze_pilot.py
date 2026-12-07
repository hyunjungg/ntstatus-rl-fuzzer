"""Pilot NTSTATUS analysis (research.md §4.2, §4.3).

  python -m kafl_fuzzer.rl.analyze_pilot --runs W1 W2 W3 --type-json T --out results/pilot \
      [--train-pool pool_train.json] [--ntstatus-h /usr/share/mingw-w64/include/ntstatus.h]

Reads $W/status_log/*.bin.lz4 (raw codes, written with --status-log) and writes
status_distribution.md, status_counts.json, status_vocab.json (and status_vocab_train.json
if --train-pool is given, built ONLY from train-pool syscalls to avoid leakage).
"""
import argparse
import glob
import json
import os
import re
from collections import Counter, defaultdict

from kafl_fuzzer.worker.ntstatus import iter_status_log
from kafl_fuzzer.rl.status import (StatusVocab, human_class, nt_success, invalid_parameter_index,
                                   rule_forced_codes, VAL_CLASSES, VAL_HANDLE, VAL_LENGTH, VAL_POINTER,
                                   SUCCESS, OTHER)

K1_MIN = 0.20
K2_MIN = 0.10


def load_names(path):
    names = {}
    if path and os.path.exists(path):
        for m in re.finditer(r"#define\s+(STATUS_\w+)\s+\(\(NTSTATUS\)0x([0-9A-Fa-f]{8})L?\)", open(path).read()):
            names.setdefault(int(m.group(2), 16), m.group(1))
    return names


def sysnum_names(type_json):
    d = json.load(open(type_json))
    d.pop("resources", None)
    return {v["sysnum"]: k for k, v in d.items() if isinstance(v, dict) and isinstance(v.get("sysnum"), int)}


class Acc:
    def __init__(self):
        self.codes = Counter()          # NT returned calls
        self.no_return = 0
        self.win32k = 0
        self.execs = 0
        self.exit = Counter()
        self.completed = 0
        self.per_sys = defaultdict(Counter)
        self.pos_total = Counter(); self.pos_fail = Counter()
        self.prev_fail_next_fail = 0; self.prev_fail_n = 0
        self.prev_ok_next_fail = 0; self.prev_ok_n = 0
        self.prog_len = Counter()
        self.labels = Counter()

    def add(self, h, sts, names, pool=None):
        self.execs += 1
        self.exit[h["exit_code"]] += 1
        self.completed += h["completed"]
        self.prog_len[h["n_prog"]] += 1
        self.labels[h["label"]] += 1
        prev = None  # previous NT call outcome in this program: True=fail
        for s in sts:
            name = names.get(s.sysnum, "sys_0x%x" % s.sysnum)
            if pool is not None and name not in pool:
                prev = None
                continue
            if s.table == 1:
                self.win32k += 1
                prev = None
                continue
            if s.value is None:
                self.no_return += 1
                prev = None
                continue
            v = s.value
            self.codes[v] += 1
            self.per_sys[name][v] += 1
            fail = not nt_success(v)
            pos = min(s.idx, 10)
            self.pos_total[pos] += 1; self.pos_fail[pos] += fail
            if prev is True:
                self.prev_fail_n += 1; self.prev_fail_next_fail += fail
            elif prev is False:
                self.prev_ok_n += 1; self.prev_ok_next_fail += fail
            prev = fail


def coverage_k(counts, q):
    tot = sum(counts.values()); acc = 0
    for k, (_, c) in enumerate(sorted(counts.items(), key=lambda kv: -kv[1]), 1):
        acc += c
        if acc / tot >= q:
            return k
    return len(counts)


def pct(a, b):
    return 100.0 * a / b if b else float("nan")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--type-json", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--train-pool", default=None)
    ap.add_argument("--ntstatus-h", default="/usr/share/mingw-w64/include/ntstatus.h")
    ap.add_argument("--min-calls-per-syscall", type=int, default=20)
    args = ap.parse_args(argv)
    os.makedirs(args.out, exist_ok=True)

    names = sysnum_names(args.type_json)
    stname = load_names(args.ntstatus_h)
    nm = lambda v: stname.get(v, "?")
    train_pool = set(json.load(open(args.train_pool))) if args.train_pool else None

    total = Acc(); per_run = {}; train = Acc() if train_pool else None
    for run in args.runs:
        a = Acc()
        sldir = os.path.join(run, "work", "status_log")
        if not os.path.isdir(sldir):
            sldir = os.path.join(run, "status_log")
        for p in sorted(glob.glob(os.path.join(sldir, "*.bin.lz4"))):
            for h, sts in iter_status_log(p):
                a.add(h, sts, names); total.add(h, sts, names)
                if train is not None:
                    train.add(h, sts, names, pool=train_pool)
        per_run[run] = a

    C = total.codes
    n_nt = sum(C.values())
    cls = Counter()
    for v, c in C.items():
        cls[human_class(v)] += c
    fails = n_nt - cls[SUCCESS]
    val_total = sum(cls[k] for k in VAL_CLASSES)
    invp = Counter({invalid_parameter_index(v): c for v, c in C.items() if invalid_parameter_index(v)})
    actionable = cls[VAL_HANDLE] + cls[VAL_LENGTH] + cls[VAL_POINTER] + sum(invp.values())
    K1 = val_total / n_nt if n_nt else 0.0
    K2 = actionable / fails if fails else 0.0

    vocab = StatusVocab.build(C, coverage=0.95, max_codes=64, forced_codes=rule_forced_codes(),
                              meta={"source_runs": args.runs, "built_from": "all pilot syscalls"})
    vocab.save(os.path.join(args.out, "status_vocab.json"))
    if train is not None:
        StatusVocab.build(train.codes, 0.95, 64, rule_forced_codes(),
                          meta={"source_runs": args.runs, "built_from": "train pool only",
                                "train_pool": args.train_pool}).save(os.path.join(args.out, "status_vocab_train.json"))

    json.dump({"nt_codes": {"0x%08X" % k: v for k, v in C.most_common()}, "no_return": total.no_return,
               "win32k_calls": total.win32k, "execs": total.execs,
               "per_syscall": {s: {"0x%08X" % k: v for k, v in c.items()} for s, c in total.per_sys.items()}},
              open(os.path.join(args.out, "status_counts.json"), "w"), indent=0)

    L = []
    w = L.append
    w("# 파일럿 NTSTATUS 분포 (자동 생성: `kafl_fuzzer/rl/analyze_pilot.py`)\n")
    w("입력 run: " + ", ".join("`%s`" % r for r in args.runs) + "\n")
    w("이름 출처: `%s` (MS-ERREF와 동일 코드값의 심볼 이름). 이름 없는 코드는 `?`.\n" % args.ntstatus_h)
    w("## 실행 요약\n")
    w("| run | execs | NT 반환 호출 | NO_RETURN | win32k 호출 | crash/kasan | timeout | 완료 비율 |")
    w("|---|---|---|---|---|---|---|---|")
    for r, a in list(per_run.items()) + [("**합계**", total)]:
        w("| %s | %d | %d | %d | %d | %d | %d | %.1f%% |" % (r, a.execs, sum(a.codes.values()), a.no_return, a.win32k,
          a.exit[1] + a.exit[3], a.exit[2], pct(a.completed, a.execs)))
    w("\n## 상위 30 상태값 (NT 반환 호출 기준, raw)\n")
    w("| 순위 | 값 | 이름 | 비율 | 누적 | 수동 분류 |")
    w("|---|---|---|---|---|---|")
    acc = 0
    for i, (v, c) in enumerate(C.most_common(30), 1):
        acc += c
        w("| %d | 0x%08X | %s | %.2f%% | %.2f%% | %s |" % (i, v, nm(v), pct(c, n_nt), pct(acc, n_nt), human_class(v)))
    w("\n서로 다른 코드 수: **%d**. 누적 비율을 덮는 상위 코드 수: 50%%→%d, 90%%→%d, 95%%→%d, 99%%→%d\n" %
      (len(C), coverage_k(C, .5), coverage_k(C, .9), coverage_k(C, .95), coverage_k(C, .99)))
    w("## 수동 분류별 비율 (참고용 — 정책 입력 아님)\n")
    w("| 분류 | 호출 수 | 비율(NT 반환 호출) |")
    w("|---|---|---|")
    for k in [SUCCESS] + list(VAL_CLASSES) + [OTHER]:
        w("| %s | %d | %.2f%% |" % (k, cls[k], pct(cls[k], n_nt)))
    w("\n### STATUS_INVALID_PARAMETER_1~12 실제 발생 횟수\n")
    w("| N | 횟수 |")
    w("|---|---|")
    for n in range(1, 13):
        w("| %d | %d |" % (n, invp[n]))
    w("\n합계 %d회 (%.3f%% of NT calls).\n" % (sum(invp.values()), pct(sum(invp.values()), n_nt)))
    w("### 목록에 없는 상위 실패 코드 (분류 추가 검토용)\n")
    w("| 값 | 이름 | 비율 |")
    w("|---|---|---|")
    for v, c in [(v, c) for v, c in C.most_common() if human_class(v) == OTHER][:15]:
        w("| 0x%08X | %s | %.2f%% |" % (v, nm(v), pct(c, n_nt)))
    eligible = {s: c for s, c in total.per_sys.items() if sum(c.values()) >= args.min_calls_per_syscall}
    const = [s for s, c in eligible.items() if len(c) == 1]
    w("\n## 시스콜별 정보량\n")
    w("호출 %d회 이상 관측된 시스콜 %d개 중 항상 같은 상태만 나온 시스콜: **%d개 (%.1f%%)**.\n" %
      (args.min_calls_per_syscall, len(eligible), len(const), pct(len(const), len(eligible))))
    w("## 프로그램 내 위치별 실패율\n")
    w("| 위치(idx, 10=10+) | NT 호출 | 실패율 |")
    w("|---|---|---|")
    for p in sorted(total.pos_total):
        w("| %d | %d | %.1f%% |" % (p, total.pos_total[p], pct(total.pos_fail[p], total.pos_total[p])))
    w("\n실패 전파: P(실패 | 직전 NT 호출 실패) = %.1f%% (n=%d), P(실패 | 직전 성공) = %.1f%% (n=%d)\n" %
      (pct(total.prev_fail_next_fail, total.prev_fail_n), total.prev_fail_n,
       pct(total.prev_ok_next_fail, total.prev_ok_n), total.prev_ok_n))
    w("## 중단 기준 판정 (§4.3, 잠정 기준)\n")
    w("- K1 = VAL_* / NT 반환 호출 = **%.2f%%** (기준 ≥ %.0f%%) → %s" % (100 * K1, 100 * K1_MIN, "통과" if K1 >= K1_MIN else "**미달**"))
    w("- K2 = (VAL_HANDLE+VAL_LENGTH+VAL_POINTER+INVALID_PARAMETER_1..12) / 실패 = **%.2f%%** (기준 ≥ %.0f%%) → %s" %
      (100 * K2, 100 * K2_MIN, "통과" if K2 >= K2_MIN else "**미달**"))
    w("\n## vocab\n")
    m = vocab.meta
    w("`status_vocab.json`: 개별 코드 %d개 (상위 코드가 %.2f%% 덮음, 64개 상한 도달=%s, rule 코드 강제 포함), 버킷 %d개, 특수 토큰 4개, 총 %d 토큰." %
      (m["individual_codes"], 100 * m["covered_by_topk"], m["truncated_at_max"],
       sum(1 for t in vocab.tokens if t.startswith("BKT_")), len(vocab)))
    if train is not None:
        w("`status_vocab_train.json`: train 풀 시스콜만으로 구축 (누수 방지).")
    open(os.path.join(args.out, "status_distribution.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L[-12:]))


if __name__ == "__main__":
    main()
