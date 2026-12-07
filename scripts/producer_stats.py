#!/usr/bin/env python3
"""Producer/consumer success stats for run dirs.
 producer success: NTSTATUS success rate of producer syscalls (dependency-map 'out' producers) in status_log
 consumer repair: for INSERT_PRODUCER steps, P(target call not VAL_* failure after | VAL_* failure before)
Usage: producer_stats.py TYPE_JSON RUN_DIR [RUN_DIR...]   (kAFL venv python)"""
import sys, glob, json, collections
from kafl_fuzzer.worker.ntstatus import iter_status_log
from kafl_fuzzer.worker.syscall_manager import SyscallManager
tj = sys.argv[1]
sm = SyscallManager.get_instance(tj)
T = json.load(open(tj)); nm = {v["sysnum"]: k.split("!")[1] for k, v in T.items() if k.startswith("ntdll!")}
dep = sm.syscall_dependency_map.get("dependent", {})
prod = {T[o]["sysnum"] for io in dep.values() for o in (io.get("out") or []) if o in T}
VAL = {"VAL_HANDLE", "VAL_POINTER", "VAL_LENGTH", "VAL_PARAM", "VAL_INFOCLASS"}
for rd in sys.argv[2:]:
    tot = ok = 0; okk = collections.Counter(); hc = hm = 0
    for f in glob.glob(f"{rd}/work/status_log/*.lz4"):
        for i, (h, sts) in enumerate(iter_status_log(f)):
            if i % 3: continue
            for s in sts:
                if s.table == 0 and s.value is not None:
                    hc += 1; hm += s.value == 0xC0000024
                if s.table == 0 and s.sysnum in prod and s.value is not None:
                    tot += 1; g = (s.value & 0xC0000000) == 0; ok += g; okk[nm.get(s.sysnum)] += g
    ip = [0, 0]; ipn = 0
    for f in glob.glob(f"{rd}/work/rl/episodes_*.jsonl"):
        for l in open(f):
            e = json.loads(l)
            for o, t in zip(e["ops"], e["tgt"]):
                if o == "INSERT_PRODUCER" and t:
                    ipn += 1
                    if t[0] in VAL: ip[0] += 1; ip[1] += (t[1] not in VAL and t[1] is not None)
    print(f"{rd.split('/runs/')[-1]:30} producer success {ok}/{tot} = {ok/max(tot,1):.1%} | distinct producers succeeding {len([k for k in okk if okk[k]])} "
          f"| OBJ_TYPE_MISMATCH {hm/max(hc,1):.2%} | INSERT_PRODUCER n={ipn}, consumer repaired {ip[1]}/{ip[0]} = {ip[1]/max(ip[0],1):.1%}")
