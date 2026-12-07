"""Episode loop for non-default strategies (research.md §5.2, §5.5).

Episode = one scheduled seed, T steps of (apply ONE action -> execute).
  terminated : kernel BugCheck ("crash") only (no bootstrap, Phi(s_T) = 0); kasan is logged, not terminal
  truncated  : t == T-1 reached (bootstrap with V(s_T); Phi NOT zeroed)
Reward:
  r_t = log1p(cov_global)/Z + beta*(gamma*Phi(s_{t+1}) - Phi(s_t)) + c*1[new unique crash]   (cov_local removed 2026-11-23)
"""
import collections
import json
import os
import zlib
import time
import numpy as np

from kafl_fuzzer.rl import actions as A
from kafl_fuzzer.rl.status import is_val_failure, human_class, VAL_CLASSES, SUCCESS
from kafl_fuzzer.worker.mutation_manager import Prog

# Only a kernel BugCheck ("crash") terminates an episode and earns the crash bonus.
# "kasan" in this harness = user-mode exception (VEH) or the allocator's global canary being
# overwritten by a kernel output write; pending classification (results/pilot) these are logged
# but neither terminal nor rewarded. Same for every arm.
TERMINAL_EXITS = ("crash",)


def _cls(s):
    """Human reference class for logging only (never a policy input)."""
    if s is None:
        return "PAD"
    if s[0] in ("win32k", 1):
        return "WIN32K"
    return human_class(s[1]) or "NO_RETURN"


def phi(statuses):
    """Fraction of returned NT calls whose status is not a human VAL_* class (0 if none)."""
    vals = [s[1] for s in statuses if s is not None and s[0] in ("nt", 0) and s[1] is not None]
    if not vals:
        return 0.0
    return sum(0 if is_val_failure(v) else 1 for v in vals) / len(vals)


def phi_count(statuses, cap=8):
    """Length-neutral potential: number of returned NT calls NOT in a VAL_* class, capped, / cap.
    Removing a failing call leaves it unchanged (unlike the ratio)."""
    ok = sum(1 for s in statuses if s is not None and s[0] in ("nt", 0) and s[1] is not None
             and not is_val_failure(s[1]))
    return min(ok, cap) / cap


def statuses_from_meta(meta, n):
    out = [None] * n
    for e in (meta.get("info", {}) or {}).get("statuses") or []:
        idx, table, value = e
        if 1 <= idx <= n:
            out[idx - 1] = (table, None if value < 0 else value)
    return out


def statuses_from_result(exec_res, n):
    out = [None] * n
    for idx, _sysnum, table, value in getattr(exec_res, "statuses", None) or []:
        if 1 <= idx <= n:
            out[idx - 1] = (table, value)
    return out


def _shared_memmap(path, dtype, n):
    """Create-or-open a zeroed memmap shared by all workers. Creation is atomic (tmp + rename) so a
    worker never maps a half-written file (3 workers start at the same time)."""
    import time as _t
    nbytes = n * np.dtype(dtype).itemsize
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        tmp = "%s.tmp.%d" % (path, os.getpid())
        np.zeros(n, dtype=dtype).tofile(tmp)
        try:
            os.link(tmp, path)          # fails if another worker won the race
        except FileExistsError:
            pass
        os.unlink(tmp)
    for _ in range(50):
        if os.path.getsize(path) == nbytes:
            break
        _t.sleep(0.1)
    return np.memmap(path, dtype=dtype, mode="r+", shape=(n,))


def hints_from_result(exec_res, n):
    """Per-call ReturnLength hint (None if absent)."""
    out = [None] * n
    rep = getattr(exec_res, "status_report", None)
    for st in (getattr(rep, "statuses", None) or []):
        h = getattr(st, "hint", None)
        if h is not None and 1 <= st.idx <= n:
            out[st.idx - 1] = h
    return out


def align(statuses, edits):
    st = list(statuses)
    for kind, pos in edits or []:
        if kind == "insert":
            st.insert(pos, None)
        elif kind == "remove":
            del st[pos]
    return st


class EpisodeRunner:
    def __init__(self, logic, worker, strategy, featurizer, mm, cfg, bitmap_size, workdir, pid):
        self.logic = logic
        self.worker = worker
        self.strategy = strategy
        self.fz = featurizer
        self.mm = mm
        self.cfg = cfg
        self.T = int(cfg.get("T", 8))
        self.gamma = float(cfg.get("gamma", 0.99))
        self.alpha = float(cfg.get("alpha", 1.0))
        self.beta = float(cfg.get("beta", 0.1))
        self.c_crash = float(cfg.get("c_crash", 1.0))
        self.Z = float(cfg.get("reward_Z", 10.0))
        self.reward_per_call = bool(cfg.get("reward_per_call", False))
        self.rare_lambda = float(cfg.get("rare_lambda", 0.0))
        self.rare_mode = cfg.get("rare_mode", "mean_calls")   # mean_calls | topk
        self.rare_k = int(cfg.get("rare_k", 16))
        self.phi_fn = phi_count if cfg.get("phi_mode", "ratio") == "count" else phi
        # shaping_mode: "potential" = beta*(gamma*Phi(s')-Phi(s)) over the whole program (v1-v4);
        # "target" = beta*(ok(target after) - ok(target before)) for the call the action targeted
        # (0 for ADD_CALL/INSERT/REMOVE). Symmetric -> break-then-fix cycles net zero; removing or
        # appending calls is not rewarded; a producer that fixes its consumer is.
        self.shaping_mode = cfg.get("shaping_mode", "potential")
        # v6: novel valid producer->consumer chain bonus, and rarity-gated repair shaping
        self.chain_bonus = float(cfg.get("chain_bonus", 0.0))
        self.repair_rare_gate = float(cfg.get("repair_rare_gate", 0.0))   # 0 = off (v5 behaviour)
        # v7: time-aware reward. Step reward (excl. crash) is scaled by time_ref / max(exec_time, floor)
        # so the policy optimises gain per second (the wall-clock AUC objective), not per execution.
        self.time_reward = bool(cfg.get("time_reward", False))
        self.time_ref = float(cfg.get("time_ref", 0.003))
        self.time_floor = float(cfg.get("time_floor", 0.0015))
        self.chain_cnt = _shared_memmap(os.path.join(workdir, "rl", "chains.u32"), np.uint32, 1 << 20)
        # 11-27 ppo_res_st: NTSTATUS-progress bonus. Potential over (syscall, raw NTSTATUS) pairs in the
        # program, Phi_st = sum 1/sqrt(N_pair). A call moving to a rarer status (e.g. passing an argument
        # check: INVALID_PARAMETER_3 -> _5) earns reward even before new edges appear.
        self.status_bonus = float(cfg.get("status_bonus", 0.0))
        self.st_cnt = _shared_memmap(os.path.join(workdir, "rl", "status_pairs.u32"), np.uint32, 1 << 20) if self.status_bonus else None
        self._last_max_rarity = 0.0
        A.load_templates(cfg.get("producer_templates"), float(cfg.get("producer_template_p", 0.8)), mm_ref=self.mm)
        self.remove_min_len = int(cfg.get("remove_min_len", 1))
        self.max_len = cfg.get("max_len")   # growth ops (INSERT_PRODUCER/ADD_CALL/INSERT) masked at len >= max_len
        # global, all-worker cumulative edge hit counts N(e) (one count per execution that hits e).
        # memmap in the shared workdir; increments are not atomic across workers (rare lost
        # increments, negligible for 1/sqrt(N)).
        self.edge_hits = _shared_memmap(os.path.join(workdir, "rl", "edge_hits.u32"), np.uint32, bitmap_size)
        self.max_cands = int(cfg.get("max_candidates", 64))
        self.oversize_ratio = float(cfg.get("payload_oversize_ratio", 0.8))
        self.global_seen = np.zeros(bitmap_size, dtype=bool)
        self.bitmap_size = bitmap_size
        d = os.path.join(workdir, "rl")
        os.makedirs(d, exist_ok=True)
        self.ep_log = open(os.path.join(d, "episodes_%02d.jsonl" % pid), "a", buffering=1)
        self.n_episodes = 0
        self.baseline_execs = 0

    def _hit(self, edges):
        """Count this execution's edges once each; return rarity score from 1/sqrt(N) after update.
        mean_calls: full sum (caller divides by #calls). topk: sum of the k largest (bounded, ~length-neutral)."""
        if edges is None or not len(edges):
            return 0.0
        self.edge_hits[edges] += 1
        w = 1.0 / np.sqrt(self.edge_hits[edges].astype(np.float64))
        self._last_max_rarity = float(w.max()) if len(w) else 0.0
        if getattr(self, "rare_mode", "mean_calls") == "topk":
            k = min(self.rare_k, len(w))
            return float(np.partition(w, len(w) - k)[-k:].sum())
        return float(w.sum())

    @staticmethod
    def valid_chain_keys(prog, statuses):
        """crc32 keys of (producer name, consumer name) pairs where the consumer uses the producer's
        handle and both returned an NT success status."""
        from kafl_fuzzer.rl.features import handle_dependencies
        prod, _ = handle_dependencies(prog)
        ok = lambda s: (s is not None and s[0] in ("nt", 0) and s[1] is not None
                        and (s[1] & 0xC0000000) == 0)
        keys = []
        for j, ps in enumerate(prod):
            if not ps or j >= len(statuses) or not ok(statuses[j]):
                continue
            for p in ps:
                if p < len(statuses) and ok(statuses[p]):
                    keys.append(zlib.crc32((prog.syscalls[p].name + "|" + prog.syscalls[j].name).encode())
                                & ((1 << 20) - 1))
        return keys

    def _chain_potential(self, keys, count_new=()):
        """Phi_c = sum over valid chains in the program of 1/sqrt(N_pair). Pairs in count_new are
        counted (N += 1) first. Rare pairs are worth more; repeated pairs decay but never vanish."""
        for k in count_new:
            self.chain_cnt[k] += 1
        return float(sum(1.0 / np.sqrt(max(int(self.chain_cnt[k]), 1)) for k in keys))

    @staticmethod
    def status_keys(prog, statuses):
        keys = []
        for j, st in enumerate(statuses):
            if j < len(prog.syscalls) and st is not None and st[0] in ("nt", 0) and st[1] is not None:
                keys.append(zlib.crc32(("%s|%08x" % (prog.syscalls[j].name, st[1] & 0xFFFFFFFF)).encode()) & ((1 << 20) - 1))
        return keys

    def _status_potential(self, keys, count_new=()):
        for k in count_new:
            self.st_cnt[k] += 1
        return float(sum(1.0 / np.sqrt(max(int(self.st_cnt[k]), 1)) for k in keys))

    def _payload_ratio(self, prog):
        return len(json.dumps(prog.to_testcase())) / max(self.worker.payload_limit, 1)

    def run(self, prog, metadata):
        t_start = time.time()
        rng = self.strategy.rng
        cur = prog.copy()
        cur.repair_syscall_dependencies()
        local = np.zeros(self.bitmap_size, dtype=bool)
        # Baseline = the seed's own coverage BEFORE any action, so cov_local rewards only
        # edges an action adds (not the seed's pre-existing coverage). One un-mutated run per
        # episode; its cost is counted in execs (self.baseline_execs) and reported in exec/s.
        base_res, _ = self.logic.execute(cur, label="mutate")
        self.baseline_execs += 1
        b_edges = getattr(base_res, "edges_nz", None)
        if b_edges is not None and len(b_edges):
            local[b_edges] = True
        self._hit(b_edges)
        statuses = statuses_from_result(base_res, len(cur.syscalls))
        if not any(s is not None for s in statuses):
            statuses = statuses_from_meta(metadata, len(cur.syscalls))
        prev = list(statuses)
        hints = hints_from_result(base_res, len(cur.syscalls))
        chain_keys = self.valid_chain_keys(cur, statuses) if self.chain_bonus else []
        st_keys = self.status_keys(cur, statuses) if self.status_bonus else []
        self.strategy.begin_episode()
        log = {"strategy": self.strategy.name, "node": metadata.get("id"), "len0": len(cur.syscalls),
               "ops": [], "r": [], "cov_local": [], "cov_global": [], "n_cands": [], "noop": 0,
               "tgt": [], "rc": [], "rr": [], "rs": [], "hint_used": 0,   # reward components: coverage, rarity, shaping  # per step: [status class of target before, after] (diagnostics only)
               "terminated": False, "exits": []}
        last_t = -1
        terminated = False
        for t in range(self.T):
            pr = self._payload_ratio(cur)
            oversized = pr > self.oversize_ratio
            cands, total = A.enumerate_candidates(self.mm, cur, oversized, self.max_cands, rng,
                                                  remove_min_len=self.remove_min_len, max_len=self.max_len)
            if not cands:
                break
            feats = self.fz.featurize(cur, statuses, prev, cands, t, self.T, pr)
            i = self.strategy.select(feats, cands, cur, statuses)
            act = cands[i]
            target_name = cur.syscalls[act.i].name if (act.i is not None and act.op not in ("ADD_CALL", "INSERT")) else None
            phi_s = self.phi_fn(statuses)
            tgt_before = _cls(statuses[act.i]) if target_name is not None else None

            work = cur.copy()
            # only offer the kernel-reported length for calls that failed with a VAL_LENGTH status
            hl = [h if (h is not None and j < len(statuses) and _cls(statuses[j]) == "VAL_LENGTH") else None
                  for j, h in enumerate(hints)]
            edits = A.apply_action(self.mm, work, act, rng, hints=hl)
            if act.op == "MUTATE" and act.i is not None and act.i < len(hl) and hl[act.i] is not None:
                log["hint_used"] += 1
            log["ops"].append(act.op)
            log["n_cands"].append(total)
            last_t = t
            truncated = (t == self.T - 1)
            if edits is None:
                # action not applicable at apply time: no execution, zero reward, state unchanged
                log["noop"] += 1
                log["tgt"].append(None)
                self.strategy.observe(0.0, False, truncated)
                log["r"].append(0.0); log["cov_local"].append(0); log["cov_global"].append(0)
                continue
            work.repair_syscall_dependencies()
            cur = work
            st_aligned = align(statuses, edits)

            exec_res, is_new = self.logic.execute(cur, label="mutate")
            n = len(cur.syscalls)
            new_st = statuses_from_result(exec_res, n)
            hints = hints_from_result(exec_res, n)
            # calls that were not reached this time keep None (PAD)
            prev, statuses = st_aligned, new_st

            edges = getattr(exec_res, "edges_nz", None)
            nl = ng = 0
            if edges is not None and len(edges):
                nl = int((~local[edges]).sum()); local[edges] = True
                ng = int((~self.global_seen[edges]).sum()); self.global_seen[edges] = True
            # log1p-compress the coverage reward: raw edge counts span 0..4500 with heavy
            # spikes, which the value head cannot predict (explained_var ~ 0). log1p keeps
            # monotonicity (more edges -> more reward) but removes the spikes. Eval metric
            # (global PT edge count) is unaffected; only the learning reward uses this.
            rl_nl = np.log1p(nl); rl_ng = np.log1p(ng)
            if self.reward_per_call:
                # length-neutral variant (OFF by default, pending approval): new global edges per
                # executed call, so appending calls does not raise reward unless efficiency rises
                rl_ng = np.log1p(ng / max(len(cur.syscalls), 1))
            terminated = exec_res.exit_reason in TERMINAL_EXITS
            log["exits"].append(exec_res.exit_reason)
            new_crash = terminated and bool(is_new)
            phi_next = 0.0 if terminated else self.phi_fn(statuses)
            # Reward = global-new-edge term + potential shaping + crash bonus. cov_local was REMOVED
            # (2026-11-23): in smoke it was length-hackable (policy appended calls, len 6.6->11.1,
            # cov_local up while cov_global fell 38.5->0.2). cov_local is still logged, not rewarded.
            rare_sum = self._hit(edges)
            r_cov = rl_ng / self.Z
            if self.rare_mode == "topk":
                r_rare = self.rare_lambda * rare_sum
            else:
                r_rare = self.rare_lambda * rare_sum / max(len(cur.syscalls), 1)   # mean over calls
            ok_ = lambda s: 1.0 if (s is not None and s[0] in ("nt", 0) and s[1] is not None
                                    and not is_val_failure(s[1])) else 0.0
            if self.shaping_mode == "aligned":
                # beta * (#ok - #ok before) over calls that existed before AND after this action
                # (newly inserted calls and the removed call are excluded). Side-effect breakages
                # (REMOVE of a producer, mutating a producer) now cost what the later repair earns,
                # so break-then-fix cycles net zero; adding/removing calls itself is not rewarded.
                r_shape = 0.0
                if not terminated:
                    for j, b in enumerate(st_aligned):
                        if b is not None and b[0] in ("nt", 0) and b[1] is not None:
                            a = statuses[j] if j < len(statuses) else None
                            r_shape += ok_(a) - ok_(b)
                    r_shape *= self.beta
            elif self.shaping_mode == "target":
                r_shape = 0.0
                if target_name is not None and act.op != "REMOVE" and not terminated:
                    j = act.i + (1 if act.op == "INSERT_PRODUCER" else 0)
                    b = st_aligned[j] if j < len(st_aligned) else None
                    a = statuses[j] if j < len(statuses) else None
                    ok = lambda s: 1.0 if (s is not None and s[0] in ("nt", 0) and s[1] is not None
                                           and not is_val_failure(s[1])) else 0.0
                    if b is not None and b[0] in ("nt", 0) and b[1] is not None:
                        r_shape = self.beta * (ok(a) - ok(b))
            else:
                r_shape = self.beta * (self.gamma * phi_next - phi_s)
            if self.repair_rare_gate and self._last_max_rarity < self.repair_rare_gate:
                r_shape = 0.0   # symmetric gate: no repair reward AND no breakage cost unless a rare edge was hit
            r_chain = 0.0
            if self.chain_bonus and not terminated:
                new_keys = self.valid_chain_keys(cur, statuses)
                phi_before = self._chain_potential(chain_keys)
                formed = list((collections.Counter(new_keys) - collections.Counter(chain_keys)).elements())
                phi_after = self._chain_potential(new_keys, count_new=formed)
                r_chain = self.chain_bonus * (phi_after - phi_before)
                chain_keys = new_keys
            r_st = 0.0
            if self.status_bonus and not terminated:
                new_st = self.status_keys(cur, statuses)
                pb = self._status_potential(st_keys)
                formed = list((collections.Counter(new_st) - collections.Counter(st_keys)).elements())
                pa = self._status_potential(new_st, count_new=formed)
                r_st = self.status_bonus * (pa - pb)
                st_keys = new_st
            r_crash = self.c_crash if new_crash else 0.0
            r = r_cov + r_rare + r_shape + r_chain + r_st
            log.setdefault("rst", []).append(r_st)
            perf = float(getattr(exec_res, "performance", 0.0) or 0.0)
            if self.time_reward:
                r = r * self.time_ref / max(perf, self.time_floor)
            r = r + r_crash
            log.setdefault("dt", []).append(perf)
            log.setdefault("rch", []).append(r_chain)
            log["rc"].append(r_cov); log["rr"].append(r_rare); log["rs"].append(r_shape)
            self.fz.update_cov(target_name, nl > 0)
            if target_name is not None and act.k is not None and act.op in ("MUTATE", "MUTATE_HANDLE"):
                before_st = st_aligned[act.i]
                after_st = statuses[act.i] if act.i < len(statuses) else None
                if before_st is not None and after_st is not None:
                    self.fz.update_arg_fix(target_name, act.k, before_st, after_st != before_st)
            self.strategy.observe(r, terminated, truncated and not terminated)
            log["r"].append(r); log["cov_local"].append(nl); log["cov_global"].append(ng)
            if target_name is not None:
                # where did the target call end up? (index shifts for INSERT_PRODUCER)
                j = act.i + (1 if act.op == "INSERT_PRODUCER" else 0)
                log["tgt"].append([tgt_before, _cls(statuses[j]) if j < len(statuses) else None])
            else:
                log["tgt"].append(None)
            if terminated:
                break

        boot = None
        if last_t >= 0 and not terminated:
            boot = self.fz.state_only(cur, statuses, min(last_t + 1, self.T), self.T, self._payload_ratio(cur))
        self.strategy.end_episode(boot)

        cls = {}
        for s in statuses:
            k = _cls(s)
            cls[k] = cls.get(k, 0) + 1
        log.update(len_end=len(cur.syscalls), status_classes=cls, terminated=terminated,
                   secs=time.time() - t_start, t=time.time(), baseline_execs=self.baseline_execs)
        self.ep_log.write(json.dumps(log) + "\n")
        self.n_episodes += 1
