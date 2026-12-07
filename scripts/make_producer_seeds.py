#!/usr/bin/env python3
"""Producer seeds: for each verified template producer P in the train pool, 3 programs =
[P(template), 1-3 consumers of P's object type with handle arg pinned to P's handle, random other args].
Written to configs/producers/seeds/; all 93 are included in configs/producers/seeds_v6/, the --seed-dir used by every arm. kAFL venv python."""
import json, os, random, glob
from kafl_fuzzer.worker.syscall_manager import SyscallManager
from kafl_fuzzer.worker.mutation_manager import MutationManager, Prog
from kafl_fuzzer.rl import actions as A
ROOT = "/home/hyunjung/work/Winkernel_RL"
sm = SyscallManager.get_instance(f"{ROOT}/kAFL/kafl/examples/windows_x86_64/type/22h2.22621.382_Types_26_Apr_v5.json",
                                 f"{ROOT}/results/pools/train_pool.json")
mm = MutationManager(sm)
A.load_templates(f"{ROOT}/configs/producers/templates.json", mm_ref=mm)
dep = sm.syscall_dependency_map.get("dependent", {})
prods = sorted({o for io in dep.values() for o in (io.get("out") or [])})
cons = sorted({i for io in dep.values() for i in (io.get("in") or [])})
out = f"{ROOT}/configs/producers/seeds"
for f in glob.glob(out + "/*"): os.remove(f)
rng = random.Random(7); n = 0
for p in sorted(A._TEMPLATES):
    if p not in prods: continue
    mine = [c for c in cons if p in A.matching_producers(c, prods)]
    for k in range(3):
        random.seed(rng.random())
        prog = Prog(); prog.syscalls = [A._TEMPLATES[p].copy()]
        for c in rng.sample(mine, min(len(mine), rng.randint(1, 3))) if mine else []:
            sc = mm.to_syscall_from_name(c)
            slots = [s for a in sc.args.values() if a is not None for s in A.handle_slots(a)]
            if not slots: continue
            s = slots[0]; s.kind, s.isPseudo, s.id, s.val, s.pinned = "retval", False, 1, None, True
            prog.syscalls.append(sc)
        prog.repair_syscall_dependencies()
        json.dump(prog.to_testcase(), open(f"{out}/{p.split('!')[1]}_{k}.json", "w")); n += 1
print(n, "seeds")
