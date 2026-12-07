"""Mutation strategies over the candidate action set (research.md §5.1, §7.1).

'default' is NOT implemented here: it is the untouched original handle_mutate path.
"""
import os
import glob
import random
import time
import numpy as np

from kafl_fuzzer.rl import actions as A
from kafl_fuzzer.rl.features import flat_features
from kafl_fuzzer.rl.status import (human_class, invalid_parameter_index, VAL_HANDLE, VAL_LENGTH)


class MutationStrategy:
    name = "base"
    learns = False

    def __init__(self, cfg, vocab, seed):
        self.cfg = cfg
        self.vocab = vocab
        self.rng = random.Random(seed)

    def begin_episode(self):
        pass

    def select(self, feats, cands, prog, statuses):
        """Return index into cands."""
        raise NotImplementedError

    def observe(self, reward, terminated, truncated):
        pass

    def end_episode(self, bootstrap_feats=None):
        pass

    def close(self):
        pass


class RandomUniform(MutationStrategy):
    name = "random"

    def select(self, feats, cands, prog, statuses):
        return self.rng.randrange(len(cands))


# default op weights carried over to the candidate set (config.MUT_OP_*: mutate_arg 50 / add_call 30 / insert 20)
DEFAULT_OP_WEIGHTS = {"MUTATE": 50.0, "MUTATE_HANDLE": 0.0, "INSERT_PRODUCER": 0.0,
                      "ADD_CALL": 30.0, "INSERT": 20.0, "REMOVE": 0.0}


def default_weighted_choice(rng, cands, weights=DEFAULT_OP_WEIGHTS):
    """Choose an op by the default weights (renormalized over available ops), then a candidate of that op uniformly."""
    by_op = {}
    for i, c in enumerate(cands):
        by_op.setdefault(c.op, []).append(i)
    ops = [o for o in by_op if weights.get(o, 0) > 0]
    if not ops:
        return rng.randrange(len(cands))
    op = rng.choices(ops, [weights[o] for o in ops], k=1)[0]
    return rng.choice(by_op[op])


def rule_tiers(cands, prog, statuses):
    """Rule priority tiers {priority: [candidate idx]} (shared by rule, BC labels, residual prior)."""
    from kafl_fuzzer.rl.features import length_args
    from kafl_fuzzer.rl.status import human_class as _hc, VAL_POINTER, VAL_INFOCLASS, OTHER, nt_success
    # rank eligible candidates by rule priority; choose uniformly within the best tier present
    tiers = {}   # priority -> [idx]
    for idx, c in enumerate(cands):
        if c.i is None or c.op in ("ADD_CALL", "INSERT", "REMOVE") or c.i >= len(statuses):
            continue
        st = statuses[c.i]
        if st is None or st[0] in ("win32k", 1) or st[1] is None:
            continue
        v = st[1]
        if nt_success(v):
            continue
        hc = _hc(v)
        k = c.k
        arg = prog.syscalls[c.i].args.get("arg%d" % k) if k is not None else None
        kind = A.top_arg_kind(arg) if arg is not None else None
        pr = None
        if hc == VAL_HANDLE and c.op in ("INSERT_PRODUCER", "MUTATE_HANDLE"):
            pr = 1
        elif invalid_parameter_index(v) and c.op == "MUTATE" and k == invalid_parameter_index(v):
            pr = 1
        elif hc == VAL_POINTER and c.op == "MUTATE" and kind == "ptr":
            pr = 2
        elif hc == VAL_LENGTH and c.op == "MUTATE" and kind == "scalar":
            pr = 2 if (k in length_args(prog.syscalls[c.i].syscall_type)) else 3
        elif hc == VAL_INFOCLASS and c.op == "MUTATE" and kind == "scalar":
            pr = 3
        elif hc in (OTHER,) and c.op == "MUTATE":   # unnumbered INVALID_PARAMETER etc.
            pr = 4
        if pr is not None:
            tiers.setdefault(pr, []).append(idx)
    return tiers


def rule_prior_logp(cands, prog, statuses, eps=0.1, weights=DEFAULT_OP_WEIGHTS):
    """log pi_rule(a|s) for the residual policy: uniform over rule's best tier if any,
    else the default op weights (renormalized, uniform within op); mixed with eps*uniform
    so every candidate stays reachable for the PPO correction."""
    C = len(cands); q = np.zeros(C)
    tiers = rule_tiers(cands, prog, statuses)
    if tiers:
        t = tiers[min(tiers)]; q[t] = 1.0 / len(t)
    else:
        by_op = {}
        for i, c in enumerate(cands):
            by_op.setdefault(c.op, []).append(i)
        ops = [o for o in by_op if weights.get(o, 0) > 0]
        if ops:
            W = sum(weights[o] for o in ops)
            for o in ops:
                for i in by_op[o]:
                    q[i] = weights[o] / W / len(by_op[o])
        else:
            q[:] = 1.0 / C
    q = (1 - eps) * q + eps / C
    return np.log(q).astype(np.float32)


class RuleNtstatus(MutationStrategy):
    """Strong hand-written NTSTATUS baseline (research log 2026-11-23, pilot-informed).

    Rules (highest-value first; all domain knowledge we have is encoded here so that
    beating `rule` is meaningful):
      R1 VAL_HANDLE (0xC0000008) / OBJECT_TYPE_MISMATCH (0xC0000024)
         -> INSERT_PRODUCER(i) or MUTATE_HANDLE(i,*)   [rebind/create a valid handle]
      R2 STATUS_INVALID_PARAMETER_N (0xC00000EF..FA)
         -> MUTATE(i, N)                               [status names the bad arg]
         Pilot: 75% of _N come from handle producers (NtCreateSection/NtLoadKeyEx/...),
         so this directly targets producer args -> more successful handle creation.
      R3 VAL_POINTER (ACCESS_VIOLATION 0xC0000005, DATATYPE_MISALIGNMENT 0x80000002)
         -> MUTATE(i,k) on a pointer arg               [bad pointer/buffer]
      R4 VAL_LENGTH (INFO_LENGTH_MISMATCH / BUFFER_OVERFLOW / BUFFER_TOO_SMALL)
         -> MUTATE(i,k) on a length/size arg (argfield), else any scalar
      R5 VAL_INFOCLASS (0xC0000003)
         -> MUTATE(i,k) on a scalar arg                [wrong information class value]
      R6 INVALID_PARAMETER (0xC000000D, unnumbered) / OTHER failure
         -> MUTATE(i,k) on any arg of the failing call [can't localize -> fuzz its args]
    With prob rule_p pick a rule-eligible candidate uniformly, else fall back to the
    default op weights. Human classes are allowed here (this is the rule baseline).
    """
    name = "rule"

    def __init__(self, cfg, vocab, seed, workdir=None, pid=0):
        super().__init__(cfg, vocab, seed)
        # behavior-cloning data collection (research log 11-26, ppo_bc): record (features, chosen index)
        self.bc_dir = os.path.join(workdir, "rl", "bc") if (cfg.get("bc_record") and workdir) else None
        if self.bc_dir:
            os.makedirs(self.bc_dir, exist_ok=True)
        self.pid = pid; self.bc_buf = []; self.bc_seq = 0
        # DAgger (Ross et al. 2011): execute the learner policy's action with prob 1-dagger_beta,
        # but always record the rule (expert) label for the visited state.
        self.dagger = None
        if cfg.get("dagger_policy"):
            import torch
            from kafl_fuzzer.rl.policy import load_policy
            torch.set_num_threads(1)
            self.dagger, _, _ = load_policy(cfg["dagger_policy"])
            self.dagger_beta = float(cfg.get("dagger_beta", 0.0))
            self.gen = torch.Generator().manual_seed(seed)

    def select(self, feats, cands, prog, statuses):
        i = self._select(feats, cands, prog, statuses)   # expert label
        if self.bc_dir is not None:
            self.bc_buf.append({"f": feats, "a": i, "op": cands[i].op, "tier": self._last_tier})
            if len(self.bc_buf) >= 2048:
                self._bc_flush()
        if self.dagger is not None and self.rng.random() >= self.dagger_beta:
            import torch
            from kafl_fuzzer.rl.policy import single_inputs
            with torch.no_grad():
                lg, _ = self.dagger(*single_inputs(feats))
                return int(torch.multinomial(torch.softmax(lg[0], -1), 1, generator=self.gen).item())
        return i

    def _bc_flush(self):
        import torch
        self.bc_seq += 1
        path = os.path.join(self.bc_dir, "w%02d_%06d.pt" % (self.pid, self.bc_seq))
        torch.save(self.bc_buf, path + ".tmp"); os.replace(path + ".tmp", path)
        self.bc_buf = []

    def close(self):
        if self.bc_dir is not None and self.bc_buf:
            self._bc_flush()

    def _select(self, feats, cands, prog, statuses):
        p = float(self.cfg.get("rule_p", 0.9))
        tiers = rule_tiers(cands, prog, statuses)
        if tiers and self.rng.random() < p:
            best = min(tiers)
            self._last_tier = tiers[best]          # all equally-correct expert answers (multi-modal label)
            return self.rng.choice(tiers[best])
        self._last_tier = None
        return default_weighted_choice(self.rng, cands)


class LinUCBBandit(MutationStrategy):
    """Shared-parameter LinUCB on flat candidate features; immediate reward only."""
    name = "bandit"
    learns = True

    def __init__(self, cfg, vocab, seed):
        super().__init__(cfg, vocab, seed)
        self.alpha = float(cfg.get("bandit_alpha", 0.5))
        self.lam = float(cfg.get("bandit_lambda", 1.0))
        self.Ainv = None
        self.b = None
        self._last_x = None

    def select(self, feats, cands, prog, statuses):
        X = flat_features(feats, len(self.vocab)).astype(np.float64)
        if self.Ainv is None:
            d = X.shape[1]
            self.Ainv = np.eye(d) / self.lam
            self.b = np.zeros(d)
        theta = self.Ainv @ self.b
        ucb = X @ theta + self.alpha * np.sqrt(np.einsum("ij,jk,ik->i", X, self.Ainv, X).clip(min=0))
        best = np.flatnonzero(ucb >= ucb.max() - 1e-12)
        i = int(self.rng.choice(list(best)))
        self._last_x = X[i]
        return i

    def observe(self, reward, terminated, truncated):
        x = self._last_x
        if x is None:
            return
        Ax = self.Ainv @ x
        self.Ainv -= np.outer(Ax, Ax) / (1.0 + x @ Ax)
        self.b += reward * x
        self._last_x = None


class PPOStrategy(MutationStrategy):
    """Actor side of PPO. mode=train: sample, record rollouts, hot-reload weights from the learner.
    mode=eval: fixed policy, sampling with a fixed seed, no recording."""
    name = "ppo"
    learns = True

    def __init__(self, cfg, vocab, seed, workdir, pid, policy_path):
        super().__init__(cfg, vocab, seed)
        import torch
        from kafl_fuzzer.rl.policy import load_policy
        self.torch = torch
        torch.set_num_threads(1)
        self.gen = torch.Generator().manual_seed(seed)
        self.mode = cfg.get("mode", "eval")
        self.policy_path = policy_path
        self.workdir = workdir
        self.pid = pid
        self._load_policy = load_policy
        self.model, self.version, _ = self._wait_policy()
        self._policy_mtime = os.path.getmtime(policy_path)
        self.rollout_dir = os.path.join(workdir, "rl", "rollouts")
        os.makedirs(self.rollout_dir, exist_ok=True)
        self.rollout_steps = int(cfg.get("rollout_steps", 512))
        self.buffer = []      # finished episodes
        self.ep = None
        self.seq = 0
        self.infer_time = 0.0

    def _wait_policy(self, timeout=600):
        t0 = time.time()
        while not os.path.exists(self.policy_path):
            if time.time() - t0 > timeout:
                raise RuntimeError("policy not found: %s" % self.policy_path)
            time.sleep(1)
        return self._load_policy(self.policy_path)

    def _maybe_reload(self):
        if self.mode != "train":
            return
        try:
            m = os.path.getmtime(self.policy_path)
        except OSError:
            return
        if m != self._policy_mtime:
            try:
                self.model, self.version, _ = self._load_policy(self.policy_path)
                self._policy_mtime = m
            except Exception:
                pass  # partially written / race: retry next episode

    def begin_episode(self):
        self._maybe_reload()
        self.ep = {"steps": [], "version": self.version}

    def select(self, feats, cands, prog, statuses):
        from kafl_fuzzer.rl.policy import single_inputs
        torch = self.torch
        t0 = time.perf_counter()
        if self.cfg.get("residual"):
            feats["prior"] = rule_prior_logp(cands, prog, statuses, float(self.cfg.get("residual_eps", 0.1)))
        with torch.no_grad():
            pr = torch.from_numpy(feats["prior"]).unsqueeze(0) if "prior" in feats else None
            logits, v = self.model(*single_inputs(feats), prior=pr)
            if self.cfg.get("algo") == "dqn":
                # epsilon-greedy over Q(s, a) = scorer output; eps decays linearly per worker
                self.n_sel = getattr(self, "n_sel", 0) + 1
                if self.mode == "train":
                    e0, e1, n = float(self.cfg.get("eps_start", 1.0)), float(self.cfg.get("eps_end", 0.05)), float(self.cfg.get("eps_steps", 100000))
                    eps = e1 + (e0 - e1) * max(0.0, 1 - self.n_sel / n)
                else:
                    eps = float(self.cfg.get("eps_eval", 0.05))
                if float(torch.rand(1, generator=self.gen)) < eps:
                    i = int(torch.randint(logits.shape[1], (1,), generator=self.gen))
                else:
                    i = int(logits[0].argmax())
                logp = 0.0
            else:
                probs = torch.softmax(logits[0], dim=-1)
                i = int(torch.multinomial(probs, 1, generator=self.gen).item())
                logp = float(torch.log(probs[i] + 1e-12))
        self.infer_time += time.perf_counter() - t0
        if self.mode == "train":
            self.ep["steps"].append({"f": feats, "a": i, "logp": logp, "v": float(v[0]),
                                     "op": cands[i].op, "r": 0.0, "term": False, "trunc": False})
        return i

    def observe(self, reward, terminated, truncated):
        if self.mode == "train" and self.ep["steps"]:
            s = self.ep["steps"][-1]
            s["r"], s["term"], s["trunc"] = float(reward), bool(terminated), bool(truncated)

    def end_episode(self, bootstrap_feats=None):
        if self.mode != "train" or not self.ep or not self.ep["steps"]:
            return
        last = self.ep["steps"][-1]
        boot = 0.0
        if not last["term"] and bootstrap_feats is not None:
            from kafl_fuzzer.rl.policy import single_inputs
            torch = self.torch
            with torch.no_grad():
                g = torch.from_numpy(bootstrap_feats["glob"]).unsqueeze(0)
                pt = torch.from_numpy(bootstrap_feats["prog_toks"]).unsqueeze(0)
                ps = torch.from_numpy(bootstrap_feats["prog_sys"]).unsqueeze(0)
                boot = float(self.model.state_value(g, pt, torch.ones(pt.shape), ps)[0])
        self.ep["bootstrap_v"] = boot
        self.ep["t_end"] = time.time()
        self.buffer.append(self.ep)
        self.ep = None
        if sum(len(e["steps"]) for e in self.buffer) >= self.rollout_steps:
            self._flush()

    def _flush(self):
        torch = self.torch
        self.seq += 1
        path = os.path.join(self.rollout_dir, "w%02d_%06d.pt" % (self.pid, self.seq))
        torch.save({"episodes": self.buffer, "pid": self.pid, "infer_time": self.infer_time,
                    "time": time.time()}, path + ".tmp")
        os.replace(path + ".tmp", path)
        self.buffer = []

    def close(self):
        if self.mode == "train" and self.buffer:
            self._flush()


def make_strategy(name, cfg, vocab, seed, workdir=None, pid=0, policy_path=None):
    if name == "random":
        return RandomUniform(cfg, vocab, seed)
    if name == "rule":
        return RuleNtstatus(cfg, vocab, seed, workdir, pid)
    if name == "bandit":
        return LinUCBBandit(cfg, vocab, seed)
    if name == "ppo":
        return PPOStrategy(cfg, vocab, seed, workdir, pid, policy_path)
    raise ValueError("unknown strategy %r" % name)
