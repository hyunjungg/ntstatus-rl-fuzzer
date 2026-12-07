"""Candidate actions over a Prog (research.md §5.3) and their application.

All structural operations keep explicitly pinned handle bindings consistent
(resource ids are positional, so inserting/removing a producer shifts them).
The default strategy never uses this module.
"""
import random
from collections import namedtuple

OPS = ("MUTATE", "MUTATE_HANDLE", "INSERT_PRODUCER", "ADD_CALL", "INSERT", "REMOVE")
OP_INDEX = {o: i for i, o in enumerate(OPS)}
CATEGORIES = ("create", "use", "indep")
CAT_INDEX = {c: i for i, c in enumerate(CATEGORIES)}
ARG_KINDS = ("scalar", "ptr", "struct", "array", "string", "resource", "funcptr", "none")
ARG_KIND_INDEX = {k: i for i, k in enumerate(ARG_KINDS)}

# Pseudo handles (NtCurrentProcess, NtCurrentThread, NtCurrentSession,
# NtCurrentProcessToken, NtCurrentThreadToken, NtCurrentThreadEffectiveToken)
PSEUDO_HANDLES = [(1 << 64) - n for n in range(1, 7)]

# MUTATE_HANDLE binding distribution
P_LIVE = 0.6      # if live handles exist
P_PSEUDO = 0.3    # remaining mass -> NULL

# op = OPS member, i = 0-based call index (or insert position), k = 1-based arg index, c = category
Action = namedtuple("Action", ["op", "i", "k", "c"])


# ---------------------------------------------------------------------------
# Arg tree helpers
# ---------------------------------------------------------------------------
def _children(arg):
    v = arg.val
    if arg.kind == "ptr" and v is not None and hasattr(v, "kind"):
        return [v]
    if arg.kind in ("struct", "array"):
        if isinstance(v, list):
            return [x for x in v if hasattr(x, "kind")]
        if v is not None and hasattr(v, "kind"):
            return [v]
    return []


def handle_slots(arg):
    """Input-handle positions inside an arg tree: Arg objects whose type is an input resource
    (kind 'retval', or a resource arg that repair downgraded to a scalar)."""
    out, stack = [], [arg]
    while stack:
        a = stack.pop()
        if a is None:
            continue
        at = a.arg_type
        if at is not None and at.type == "resource" and at.inout == "in":
            out.append(a)
            continue
        stack.extend(_children(a))
    return out


def top_arg_kind(arg):
    if arg is None:
        return "none"
    k = arg.kind
    if k in ("byte", "word", "dword", "qword"):
        at = arg.arg_type
        return "resource" if (at is not None and at.type == "resource") else "scalar"
    if k in ("rsc", "retval"):
        return "resource"
    return k if k in ARG_KIND_INDEX else "none"


def arg_mutable(arg):
    """Whether MutationManager._mutate_arg can change this top-level arg."""
    if arg is None:
        return False
    k = arg.kind
    if k in ("rsc", "retval", "funcptr") or k is None:
        return False
    if k in ("byte", "word", "dword", "qword"):
        at = arg.arg_type
        return not (at is not None and at.inout == "out")
    return True


def _n_out(syscall):
    return len(syscall.syscall_type.resource_inout.get("out") or ())


def _all_args(prog, start=0):
    for sc in prog.syscalls[start:]:
        for a in sc.args.values():
            stack = [a]
            while stack:
                x = stack.pop()
                if x is None:
                    continue
                yield x
                stack.extend(_children(x))


def _shift_pinned(prog, from_id, delta, drop_ids=()):
    """Positional resource ids >= from_id move by delta; pinned refs to drop_ids are unpinned."""
    drop = set(drop_ids)
    for a in _all_args(prog):
        if a.kind == "retval" and not a.isPseudo and a.pinned and a.id is not None:
            if a.id in drop:
                a.pinned = False
            elif a.id >= from_id:
                a.id += delta


def live_handle_ids(prog, call_idx0):
    """Handle ids produced before call call_idx0 (0-based) and not closed."""
    n = len(prog.get_resources_upto(call_idx0))
    return [r for r in range(1, n + 1) if r not in prog.closed_resource_ids]


# ---------------------------------------------------------------------------
# Availability
# ---------------------------------------------------------------------------
def _producers_for(mm, slot):
    dep = mm.syscall_manager.syscall_dependency_map.get("dependent", {})
    types = list(slot.arg_type.rsc_type) if slot.arg_type is not None else ["Any"]
    out = []
    if "Any" in types:
        for io in dep.values():
            out.extend(io.get("out") or [])
    for t in types:
        if t != "Any":
            out.extend((dep.get(t) or {}).get("out") or [])
    return sorted(set(out))


def category_available(mm, prog, c, syscall_len):
    dep = mm.syscall_manager.syscall_dependency_map
    if c == "create":
        return any((io or {}).get("out") for io in dep.get("dependent", {}).values())
    if c == "use":
        return len(prog.get_resources_upto(syscall_len)) > 0
    return bool(dep.get("independent"))


# ---------------------------------------------------------------------------
# Candidate enumeration
# ---------------------------------------------------------------------------
def enumerate_candidates(mm, prog, oversized, max_candidates=64, rng=random, remove_min_len=1, max_len=None):
    """Returns (candidates, n_before_cap). REMOVE only offered when len(prog) > remove_min_len."""
    cands = []
    n = len(prog.syscalls)
    for i, sc in enumerate(prog.syscalls):
        for k in range(1, sc.argnum + 1):
            a = sc.args.get("arg%d" % k)
            if arg_mutable(a):
                cands.append(Action("MUTATE", i, k, None))
            if a is not None and handle_slots(a):
                cands.append(Action("MUTATE_HANDLE", i, k, None))
    grow_ok = (max_len is None) or (n < max_len)
    if not oversized and grow_ok:
        for i, sc in enumerate(prog.syscalls):
            if any(handle_slots(a) for a in sc.args.values() if a is not None):
                cands.append(Action("INSERT_PRODUCER", i, None, None))
        for c in CATEGORIES:
            if category_available(mm, prog, c, n):
                cands.append(Action("ADD_CALL", None, None, c))
        if n > 1:
            for c in CATEGORIES:
                # insert position is sampled at apply time (same as the default 'insert')
                if c != "use" or category_available(mm, prog, c, 1):
                    cands.append(Action("INSERT", None, None, c))
    if not oversized and n > max(1, remove_min_len):
        for i in range(n):
            cands.append(Action("REMOVE", i, None, None))
    total = len(cands)
    if total > max_candidates:
        cands = rng.sample(cands, max_candidates)
    return cands, total


# ---------------------------------------------------------------------------
# Application. Each returns a list of structural edits for status alignment:
#   ("insert", pos) | ("remove", pos); [] if no structure change; None if no-op.
# Caller must run prog.repair_syscall_dependencies() afterwards.
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Verified producer templates (configs/producers/templates.json): producer calls whose args were
# checked in the VM to return STATUS_SUCCESS and a closable handle. INSERT_PRODUCER prefers them.
# ---------------------------------------------------------------------------
_TEMPLATES = {}        # syscall name (ntdll!X) -> Syscall object (copied on use)
TEMPLATE_P = 0.8


def load_templates(path, p=0.8, mm_ref=None):
    global TEMPLATE_P
    import json
    from kafl_fuzzer.worker.mutation_manager import Prog
    TEMPLATE_P = p
    _TEMPLATES.clear()
    if not path:
        return 0
    def fill(t, r):
        """NULL ptrs in templates carry no 'val'; borrow a type-correct one from a random
        instance (r) so later mutations that un-NULL the pointer have valid content."""
        if not isinstance(t, dict) or not isinstance(r, dict):
            return
        if t.get("kind") == "ptr":
            if "val" not in t:
                t["val"] = r.get("val") if r.get("kind") == "ptr" else {"kind": "qword", "val": 0}
            else:
                fill(t["val"], r.get("val") if r.get("kind") == "ptr" else None)
        elif t.get("kind") == "struct" and r.get("kind") == "struct":
            rf = {f.get("offset"): f for f in r.get("val", [])}
            for f in t.get("val", []):
                fill(f, rf.get(f.get("offset")))
    if mm_ref is None:
        return 0
    for name, sc in json.load(open(path)).items():
        try:
            sc = json.loads(json.dumps(sc))
            rnd = mm_ref.to_syscall_from_name(sc["name"])
            p0 = Prog()
            for k in range(1, sc["argnum"] + 1):
                fill(sc[f"arg{k}"], p0.serialize_arg(rnd.args[f"arg{k}"]))
            _TEMPLATES[sc["name"]] = Prog().to_prog_from({"syscalls": [dict(sc, idx=0)]}).syscalls[0]
        except Exception as e:
            print("[rl] template %s skipped: %r" % (name, e))
    return len(_TEMPLATES)


# Object-type matching (resource types in the type json are all "Any", so the dependency map
# offers every producer for every handle slot -> mostly OBJECT_TYPE_MISMATCH). Consumer name
# keyword (longest match) -> producer name suffixes for that object type.
_OBJ = [
    ("ThreadToken", ["OpenThreadToken", "OpenThreadTokenEx"]),
    ("ProcessToken", ["OpenProcessToken", "OpenProcessTokenEx"]),
    ("Token", ["OpenProcessToken", "OpenProcessTokenEx", "OpenThreadToken", "OpenThreadTokenEx",
               "CreateToken", "CreateTokenEx", "CreateLowBoxToken", "DuplicateToken"]),
    ("AccessCheck", ["OpenProcessToken", "OpenProcessTokenEx", "DuplicateToken"]),
    ("PrivilegeCheck", ["OpenProcessToken", "OpenProcessTokenEx", "DuplicateToken"]),
    ("WaitCompletionPacket", ["CreateWaitCompletionPacket"]),
    ("IoCompletion", ["CreateIoCompletion", "OpenIoCompletion"]),
    ("CrossVmEvent", ["CreateCrossVmEvent"]), ("CrossVmMutant", ["CreateCrossVmMutant"]),
    ("KeyedEvent", ["CreateKeyedEvent", "OpenKeyedEvent"]),
    ("Event", ["CreateEvent", "OpenEvent"]),
    ("Mutant", ["CreateMutant", "OpenMutant"]),
    ("Semaphore", ["CreateSemaphore", "OpenSemaphore"]),
    ("TimerResolution", []),
    ("Timer", ["CreateTimer", "OpenTimer", "CreateTimer2", "CreateIRTimer"]),
    ("JobSet", []), ("Job", ["CreateJobObject", "OpenJobObject"]),
    ("SymbolicLink", ["CreateSymbolicLinkObject", "OpenSymbolicLinkObject"]),
    ("Directory", ["CreateDirectoryObject", "CreateDirectoryObjectEx", "OpenDirectoryObject", "CreateFile", "OpenFile"]),
    ("File", ["CreateFile", "OpenFile", "CreateNamedPipeFile", "CreateMailslotFile"]),
    ("IoControl", ["CreateFile", "OpenFile"]), ("Ea", ["CreateFile", "OpenFile"]),
    ("CancelIo", ["CreateFile", "OpenFile"]), ("Flush", ["CreateFile", "OpenFile"]),
    ("Alpc", ["AlpcCreatePort", "AlpcConnectPort"]),
    ("Port", ["CreatePort", "CreateWaitablePort", "ConnectPort", "AlpcCreatePort"]),
    ("Debug", ["CreateDebugObject"]),
    ("WorkerFactory", ["CreateWorkerFactory"]),
    ("Partition", ["CreatePartition", "OpenPartition"]),
    ("Profile", ["CreateProfile", "CreateProfileEx"]),
    ("Session", ["OpenSession"]), ("IoRing", ["CreateIoRing"]), ("Enclave", ["CreateEnclave"]),
    ("Thread", ["CreateThread", "CreateThreadEx", "OpenThread"]),
    ("Process", ["OpenProcess", "CreateProcess", "CreateProcessEx", "CreateUserProcess", "DuplicateObject"]),
]
MATCH_P = 0.9


def matching_producers(consumer_name, producers):
    """Producers of the object type the consumer expects (by name keyword), or [] if unknown."""
    n = consumer_name.split("!")[-1]
    best = None
    for kw, sufs in _OBJ:
        if kw in n and (best is None or len(kw) > len(best[0])):
            best = (kw, sufs)
    if not best:
        return []
    want = {"ntdll!Nt" + s for s in best[1]}
    return [p for p in producers if p in want]


def _pick_producer(mm, producers, rng, consumer_name=None):
    if consumer_name:
        m = matching_producers(consumer_name, producers)
        if m and rng.random() < MATCH_P:
            producers = m
    with_tpl = [p for p in producers if p in _TEMPLATES]
    if with_tpl and rng.random() < TEMPLATE_P:
        return _TEMPLATES[rng.choice(with_tpl)].copy()
    return mm.to_syscall_from_name(rng.choice(producers))


# ---------------------------------------------------------------------------
# ReturnLength hints: the harness reports *hint_arg after each call (STATUS_FLAG_HINT).
# ---------------------------------------------------------------------------
HINT_MAX = 0x40000   # cap the buffer we will allocate from a hint (256 KiB)


def hint_arg_index(syscall_type):
    """1-based index of the ReturnLength-style out param: last top-level arg that is ptr->scalar."""
    k = syscall_type.argnum
    t = syscall_type.arg_types.get("arg%d" % k)
    if t is not None and t.type == "ptr" and t.content is not None and t.content.type == "scalar":
        return k
    return None


def len_buf_pairs(syscall_type):
    """{length_arg_k: buffer_arg_k} for top-level args. From array_size_info, else the
    convention (..., buffer ptr, length scalar, ReturnLength ptr)."""
    pairs = {}
    for bk in range(1, syscall_type.argnum + 1):
        t = syscall_type.arg_types.get("arg%d" % bk)
        c = t.content if (t is not None and t.type == "ptr") else None
        if c is not None and c.type == "array":
            info = c.array_size_info or {}
            if info.get("kind") == "argfield" and info.get("idx"):
                pairs[int(info["idx"])] = bk
    h = hint_arg_index(syscall_type)
    if h and h >= 3 and (h - 1) not in pairs:
        lt = syscall_type.arg_types.get("arg%d" % (h - 1)); bt = syscall_type.arg_types.get("arg%d" % (h - 2))
        if lt is not None and lt.type == "scalar" and bt is not None and bt.type == "ptr":
            pairs[h - 1] = h - 2
    return pairs


def apply_length_hint(prog, i, k, hint):
    """Set length arg k of call i to the kernel-reported size and grow its buffer. True if applied."""
    sc = prog.syscalls[i]
    pairs = len_buf_pairs(sc.syscall_type)
    if k not in pairs or not hint or hint > HINT_MAX:
        return False
    la = sc.args.get("arg%d" % k); ba = sc.args.get("arg%d" % pairs[k])
    if la is None or ba is None or la.kind not in ("byte", "word", "dword", "qword") or ba.kind != "ptr":
        return False
    la.val = int(hint)
    ba.isNull = False
    inner = ba.val
    if inner is not None and getattr(inner, "kind", None) == "array" and getattr(inner, "width", 0):
        w = inner.width
        newc = (int(hint) + w - 1) // w
        if isinstance(inner.val, list):
            if not inner.val:
                return False          # heterogeneous array with no element template: cannot grow safely
            while len(inner.val) < newc:
                inner.val.append(inner.val[-1].copy())
            inner.val = inner.val[:newc]
        inner.count = newc
        ba.size = max(ba.size or 0, newc * w)
    else:
        ba.size = max(ba.size or 0, int(hint))
    return True


def _insert_call(prog, pos, syscall):
    new_first_id = len(prog.get_resources_upto(pos)) + 1
    k = _n_out(syscall)
    if k:
        _shift_pinned(prog, new_first_id, k)
    prog.syscalls.insert(pos, syscall)
    return new_first_id if k else None


def apply_action(mm, prog, action, rng=random, hints=None):
    """hints: per-call kernel-reported required length for calls whose last status was VAL_LENGTH (else None)."""
    op = action.op
    if op == "MUTATE":
        if hints is not None and action.i < len(hints) and hints[action.i] is not None:
            if apply_length_hint(prog, action.i, action.k, hints[action.i]):
                return []
        a = prog.syscalls[action.i].args["arg%d" % action.k]
        mm._mutate_arg(a, prog)
        return []

    if op == "MUTATE_HANDLE":
        sc = prog.syscalls[action.i]
        slots = handle_slots(sc.args["arg%d" % action.k])
        if not slots:
            return None
        slot = rng.choice(slots)
        live = [r for r in live_handle_ids(prog, action.i) if not (slot.kind == "retval" and slot.id == r and not slot.isPseudo)]
        u = rng.random()
        slot.kind = "retval"
        if live and u < P_LIVE:
            slot.isPseudo, slot.id, slot.val, slot.pinned = False, rng.choice(live), None, True
        elif u < (P_LIVE + P_PSEUDO if live else 0.85):
            slot.isPseudo, slot.val, slot.pinned = True, rng.choice(PSEUDO_HANDLES), False
        else:
            slot.isPseudo, slot.val, slot.pinned = True, 0, False
        return []

    if op == "INSERT_PRODUCER":
        target = prog.syscalls[action.i]
        slots = [s for a in target.args.values() if a is not None for s in handle_slots(a)]
        if not slots:
            return None
        slot = rng.choice(slots)
        producers = _producers_for(mm, slot)
        if not producers:
            return None
        prod = _pick_producer(mm, producers, rng, consumer_name=target.name)
        new_id = _insert_call(prog, action.i, prod)
        if new_id is not None:
            slot.kind, slot.isPseudo, slot.id, slot.val, slot.pinned = "retval", False, new_id, None, True
        return [("insert", action.i)]

    if op in ("ADD_CALL", "INSERT"):
        n = len(prog.syscalls)
        if op == "ADD_CALL":
            pos = n
        else:
            if n < 2:
                return None
            pos = rng.randint(1, n - 1)  # == default insert(): 1-based idx in [2, n]
        c = action.c
        if c == "create":
            sc = mm._add_resource_creation_call(prog, pos)
        elif c == "use":
            sc = mm._add_resource_usage_call(prog, pos)
        else:
            sc = mm._add_independent_call(prog)
        if sc is None:
            return None
        _insert_call(prog, pos, sc)
        return [("insert", pos)]

    if op == "REMOVE":
        if len(prog.syscalls) < 2:
            return None
        i = action.i
        sc = prog.syscalls[i]
        k = _n_out(sc)
        if k:
            first = len(prog.get_resources_upto(i)) + 1
            removed = list(range(first, first + k))
            del prog.syscalls[i]
            _shift_pinned(prog, first + k, -k, drop_ids=removed)
        else:
            del prog.syscalls[i]
        return [("remove", i)]

    raise ValueError("unknown op %r" % (op,))
