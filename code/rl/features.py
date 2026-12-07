"""State / candidate features (research.md §5.4). See results/env/features.md.

Status information enters ONLY through (all removed/randomized together in nostatus/nuisance):
  tokens   : cand_tok      - target call's last status
             cand_tok_prod - status of the call that PRODUCED the target call's bound handle (dependency)
             cand_tok_prev - status of the call right before the target (local order)
             prog_toks     - all calls (mean-pooled embedding in PPO)
  numeric  : CHANGED, PARAM_MATCH, FIRST_FAIL, PROD_FAILED, DOWNSTREAM_FAIL
"Failure" for the numeric flags is the NTSTATUS severity bits (not NT_SUCCESS), never the
human VAL_* classes.

feature_mode:
  full      - as above
  nostatus  - all status tokens := PAD, all status numeric columns := 0                     (RQ4)
  nuisance  - status tokens := uniform random vocab ids, status flags := Bernoulli(p) noise (RQ4 capacity control)
"""
import random
import numpy as np

from kafl_fuzzer.rl import actions as A
from kafl_fuzzer.rl.status import invalid_parameter_index, nt_success

N_OPS = len(A.OPS)
N_CAT = len(A.CATEGORIES)
N_KIND = len(A.ARG_KINDS)

# candidate numeric columns
COL_OP = 0
COL_CAT = COL_OP + N_OPS
COL_KIND = COL_CAT + N_CAT
COL_HAS_HANDLE = COL_KIND + N_KIND
COL_POS = COL_HAS_HANDLE + 1
COL_COV_MA = COL_POS + 1
COL_HAS_TARGET = COL_COV_MA + 1
COL_HAS_PROD = COL_HAS_TARGET + 1       # target's handle is bound to an earlier call (structure, not status)
COL_IS_LEN = COL_HAS_PROD + 1           # arg k is the size/count of a buffer (type.json argfield) - structure
COL_IS_PTR = COL_IS_LEN + 1             # arg k is a pointer - structure
# status-derived numeric columns
COL_CHANGED = COL_IS_PTR + 1
COL_PARAM_MATCH = COL_CHANGED + 1
COL_FIRST_FAIL = COL_PARAM_MATCH + 1    # target is the first failing NT call in the program
COL_PROD_FAILED = COL_FIRST_FAIL + 1    # some producer of target's handles failed / did not return
COL_DOWNSTREAM_FAIL = COL_PROD_FAILED + 1  # (normalized) # later failing calls consuming a handle made by target
COL_ARG_FIX = COL_DOWNSTREAM_FAIL + 1   # online attribution: EMA P(target status changes | arg k mutated, same status token)
COL_ARG_FIX_N = COL_ARG_FIX + 1         # confidence of the above: min(n/10, 1)
CAND_DIM = COL_ARG_FIX_N + 1
STATUS_COLS = [COL_CHANGED, COL_PARAM_MATCH, COL_FIRST_FAIL, COL_PROD_FAILED, COL_DOWNSTREAM_FAIL,
               COL_ARG_FIX, COL_ARG_FIX_N]
TOKEN_KEYS = ("cand_tok", "cand_tok_prod", "cand_tok_prev")

# global numeric columns (no status-derived information)
GLOB_LEN, GLOB_LIVE, GLOB_PAYLOAD, GLOB_T = range(4)
GLOB_DIM = 4

SYS_NT_MAX = 512        # NT sysnums are < 0x1000; cap at 512 (observed max ~470)
N_SYS = SYS_NT_MAX + 1   # extra slot (index SYS_NT_MAX) for any win32k / out-of-range syscall


def syscall_slot(sysnum):
    return sysnum if (0 <= sysnum < SYS_NT_MAX) else SYS_NT_MAX


MAX_LEN_NORM = 32.0
MAX_LIVE_NORM = 16.0
DOWNSTREAM_NORM = 4.0
NUISANCE_P = 0.1


def _failed(st):
    """True if the call ran and failed (or did not return); False if success; None if unknown/win32k."""
    if st is None or st[0] in ("win32k", 1):
        return None
    return st[1] is None or not nt_success(st[1])


def length_args(syscall_type):
    """1-based top-level arg indices referenced as the size of some array (array_size_info kind=argfield)."""
    cache = getattr(syscall_type, "_len_args", None)
    if cache is not None:
        return cache
    out = set()
    stack = list(syscall_type.arg_types.values())
    while stack:
        t = stack.pop()
        if t is None:
            continue
        if t.type == "array":
            info = t.array_size_info or {}
            if info.get("kind") == "argfield" and info.get("idx"):
                out.add(int(info["idx"]))  # stored as idx+1 by SyscallManager -> 1-based arg index
        if t.content is not None:
            stack.append(t.content)
        stack.extend(t.fields or [])
    syscall_type._len_args = out
    return out


def handle_dependencies(prog):
    """Returns (producer_of_call: list[set[int]], consumers_of_call: list[set[int]]) via bound handle ids."""
    n = len(prog.syscalls)
    id_owner = {}
    cnt = 0
    for j, sc in enumerate(prog.syscalls):
        for _ in range(len(sc.syscall_type.resource_inout.get("out") or ())):
            cnt += 1
            id_owner[cnt] = j
    prod = [set() for _ in range(n)]
    cons = [set() for _ in range(n)]
    for j, sc in enumerate(prog.syscalls):
        for a in sc.args.values():
            if a is None:
                continue
            for s in A.handle_slots(a):
                if s.kind == "retval" and not s.isPseudo and s.id is not None:
                    o = id_owner.get(s.id)
                    if o is not None and o < j:
                        prod[j].add(o)
                        cons[o].add(j)
    return prod, cons


class Featurizer:
    def __init__(self, vocab, mode="full", seed=0, cov_ema=0.9):
        assert mode in ("full", "nostatus", "nuisance")
        self.vocab = vocab
        self.mode = mode
        self.rng = random.Random(seed ^ 0x5EED)
        self.cov_ema = cov_ema
        self.cov_ma = {}  # syscall name -> EMA of "action on this call found new local edges"
        self.arg_fix = {}  # (syscall name, k, status token) -> [ema, n]
        self.arg_fix_ema = 0.9

    def tok(self, st):
        """st: None (not executed / unknown) or (table, value|None)."""
        if st is None:
            return self.vocab.pad
        return self.vocab.token(st[0], st[1])

    def update_arg_fix(self, syscall_name, k, before_st, changed):
        """Online attribution: did mutating arg k change the target call's status (given its prior status)?"""
        if syscall_name is None or k is None or before_st is None:
            return
        key = (syscall_name, k, self.tok(before_st))
        e = self.arg_fix.get(key)
        if e is None:
            e = self.arg_fix[key] = [0.0, 0]
        e[0] = self.arg_fix_ema * e[0] + (1 - self.arg_fix_ema) * (1.0 if changed else 0.0) if e[1] else (1.0 if changed else 0.0)
        e[1] += 1

    def update_cov(self, syscall_name, found_new):
        if syscall_name is None:
            return
        m = self.cov_ma.get(syscall_name, 0.0)
        self.cov_ma[syscall_name] = self.cov_ema * m + (1 - self.cov_ema) * (1.0 if found_new else 0.0)

    def featurize(self, prog, statuses, prev_statuses, cands, t, T, payload_ratio):
        """statuses / prev_statuses: lists aligned with prog.syscalls of None|(table, value|None)."""
        n = len(prog.syscalls)
        C = len(cands)
        pad = self.vocab.pad
        cn = np.zeros((C, CAND_DIM), dtype=np.float32)
        ct = np.full((C,), pad, dtype=np.int64)
        cp = np.full((C,), pad, dtype=np.int64)
        cv = np.full((C,), pad, dtype=np.int64)

        call_tok = [self.tok(s) for s in statuses]
        fails = [_failed(s) for s in statuses]
        changed = [1.0 if (prev_statuses[j] is not None and statuses[j] is not None
                           and prev_statuses[j] != statuses[j]) else 0.0 for j in range(n)]
        first_fail = next((j for j in range(n) if fails[j]), None)
        prod, cons = handle_dependencies(prog) if C else ([], [])

        for ci, a in enumerate(cands):
            cn[ci, COL_OP + A.OP_INDEX[a.op]] = 1.0
            if a.c is not None:
                cn[ci, COL_CAT + A.CAT_INDEX[a.c]] = 1.0
            if a.i is None or a.op in ("ADD_CALL", "INSERT"):
                cn[ci, COL_KIND + A.ARG_KIND_INDEX["none"]] = 1.0
                continue
            j = a.i
            sc = prog.syscalls[j]
            cn[ci, COL_HAS_TARGET] = 1.0
            cn[ci, COL_POS] = (j + 1) / max(n, 1)
            cn[ci, COL_COV_MA] = self.cov_ma.get(sc.name, 0.0)
            cn[ci, COL_CHANGED] = changed[j]
            cn[ci, COL_FIRST_FAIL] = 1.0 if first_fail == j else 0.0
            ct[ci] = call_tok[j]
            if j > 0:
                cv[ci] = call_tok[j - 1]
            if prod[j]:
                cn[ci, COL_HAS_PROD] = 1.0
                p0 = max(prod[j])                      # nearest producer
                cp[ci] = call_tok[p0]
                cn[ci, COL_PROD_FAILED] = 1.0 if any(fails[p] for p in prod[j]) else 0.0
            if cons[j]:
                cn[ci, COL_DOWNSTREAM_FAIL] = min(sum(1 for c in cons[j] if fails[c]) / DOWNSTREAM_NORM, 1.0)
            if a.k is not None:
                arg = sc.args.get("arg%d" % a.k)
                kind = A.top_arg_kind(arg)
                cn[ci, COL_KIND + A.ARG_KIND_INDEX[kind]] = 1.0
                cn[ci, COL_IS_LEN] = 1.0 if a.k in length_args(sc.syscall_type) else 0.0
                cn[ci, COL_IS_PTR] = 1.0 if kind == "ptr" else 0.0
                if statuses[j] is not None:
                    e = self.arg_fix.get((sc.name, a.k, call_tok[j]))
                    if e is not None:
                        cn[ci, COL_ARG_FIX] = e[0]
                        cn[ci, COL_ARG_FIX_N] = min(e[1] / 10.0, 1.0)
                cn[ci, COL_HAS_HANDLE] = 1.0 if (arg is not None and A.handle_slots(arg)) else 0.0
                st = statuses[j]
                if st is not None and st[1] is not None and invalid_parameter_index(st[1]) == a.k:
                    cn[ci, COL_PARAM_MATCH] = 1.0
            else:
                cn[ci, COL_KIND + A.ARG_KIND_INDEX["none"]] = 1.0
                cn[ci, COL_HAS_HANDLE] = 1.0 if any(A.handle_slots(x) for x in sc.args.values() if x is not None) else 0.0

        g = np.zeros((GLOB_DIM,), dtype=np.float32)
        g[GLOB_LEN] = min(n / MAX_LEN_NORM, 1.0)
        g[GLOB_LIVE] = min(len(A.live_handle_ids(prog, n)) / MAX_LIVE_NORM, 1.0)
        g[GLOB_PAYLOAD] = min(payload_ratio, 1.0)
        g[GLOB_T] = t / max(T, 1)

        pt = np.asarray(call_tok if call_tok else [pad], dtype=np.int64)
        # syscall identity per call (structure, not status): win32k (>=0x1000) folded into one slot
        ps = np.asarray([syscall_slot(sc.sysnum) for sc in prog.syscalls] or [0], dtype=np.int64)
        f = {"cand_num": cn, "cand_tok": ct, "cand_tok_prod": cp, "cand_tok_prev": cv,
             "glob": g, "prog_toks": pt, "prog_sys": ps}
        return self._apply_mode(f)

    def _apply_mode(self, f):
        if self.mode == "full":
            return f
        cn = f["cand_num"]
        C = cn.shape[0]
        if self.mode == "nostatus":
            for k in TOKEN_KEYS:
                f[k][:] = self.vocab.pad
            f["prog_toks"][:] = self.vocab.pad
            cn[:, STATUS_COLS] = 0.0
        else:  # nuisance
            V = len(self.vocab)
            for k in TOKEN_KEYS:
                f[k] = np.asarray([self.rng.randrange(V) for _ in range(C)], dtype=np.int64)
            f["prog_toks"] = np.asarray([self.rng.randrange(V) for _ in range(len(f["prog_toks"]))], dtype=np.int64)
            for col in STATUS_COLS:
                cn[:, col] = [1.0 if self.rng.random() < NUISANCE_P else 0.0 for _ in range(C)]
        return f

    def state_only(self, prog, statuses, t, T, payload_ratio):
        """Features for V(s) bootstrap at truncation (no candidates)."""
        f = self.featurize(prog, statuses, statuses, [], t, T, payload_ratio)
        return {"glob": f["glob"], "prog_toks": f["prog_toks"], "prog_sys": f["prog_sys"]}


def flat_features(f, V):
    """Fixed-length vectors for linear models (bandit):
    per-candidate [cand_num | onehot(tok) | onehot(tok_prod) | onehot(tok_prev) | glob | hist(prog_toks) | 1]."""
    C = f["cand_num"].shape[0]
    parts = [f["cand_num"]]
    for k in TOKEN_KEYS:
        oh = np.zeros((C, V), dtype=np.float32)
        oh[np.arange(C), f[k]] = 1.0
        parts.append(oh)
    hist = np.bincount(f["prog_toks"], minlength=V).astype(np.float32)
    hist /= max(hist.sum(), 1.0)
    parts.append(np.broadcast_to(np.concatenate([f["glob"], hist]), (C, f["glob"].shape[0] + V)))
    parts.append(np.ones((C, 1), dtype=np.float32))
    return np.concatenate(parts, axis=1)
