"""PPO learner process.

  python -m kafl_fuzzer.rl.learner --workdir W --rl-config cfg.json --vocab status_vocab.json

Workers (PPOStrategy, mode=train) write rollout files to W/rl/rollouts/*.pt and hot-reload
W/rl/policy.pt. The learner consumes rollouts, runs PPO updates, writes a new policy version
and appends diagnostics to W/rl/train_log.csv (entropy, approx KL, clip fraction, value loss,
policy loss, explained variance, episode reward, op distribution, staleness, steps/sec).
"""
import argparse
import csv
import glob
import json
import os
import random
import shutil
import time
from collections import Counter

import numpy as np
import torch

from kafl_fuzzer.rl.policy import SharedScorerPolicy, save_policy
from kafl_fuzzer.rl.status import StatusVocab
from kafl_fuzzer.rl.actions import OPS

DEFAULTS = dict(gamma=0.99, lam=0.95, lr=3e-4, clip=0.2, epochs=4, minibatch=256,
                batch_steps=2048, vf_coef=0.5, ent_coef=0.01, max_grad_norm=0.5,
                emb_dim=8, hidden=64, seed=0, total_steps=0, vclip=0.5)


class RunningStd:
    """Welford running std of the reward stream (no clipping). Scales rewards before GAE
    so value targets stay O(1) across episodes/variants. Shared across the whole run."""
    def __init__(self, eps=1e-4):
        self.mean = 0.0; self.var = 1.0; self.count = eps
    def update(self, x):
        x = np.asarray(x, dtype=np.float64)
        if x.size == 0: return
        bm, bv, bc = x.mean(), x.var(), x.size
        d = bm - self.mean; tot = self.count + bc
        self.mean += d * bc / tot
        m_a = self.var * self.count; m_b = bv * bc
        self.var = (m_a + m_b + d*d * self.count * bc / tot) / tot
        self.count = tot
    @property
    def std(self):
        return float(np.sqrt(self.var)) + 1e-8


def gae(episode, gamma, lam):
    steps = episode["steps"]
    T = len(steps)
    adv = np.zeros(T, dtype=np.float32)
    last = 0.0
    for t in reversed(range(T)):
        s = steps[t]
        if t == T - 1:
            next_v = 0.0 if s["term"] else float(episode.get("bootstrap_v", 0.0))
            nonterminal = 0.0 if s["term"] else 1.0
        else:
            next_v = steps[t + 1]["v"]
            nonterminal = 1.0
        delta = s["r"] + gamma * next_v * nonterminal - s["v"]
        last = delta + gamma * lam * nonterminal * last
        adv[t] = last
    ret = adv + np.asarray([s["v"] for s in steps], dtype=np.float32)
    return adv, ret


def collate(items):
    B = len(items)
    C = max(it["f"]["cand_num"].shape[0] for it in items)
    L = max(len(it["f"]["prog_toks"]) for it in items)
    D = items[0]["f"]["cand_num"].shape[1]
    G = items[0]["f"]["glob"].shape[0]
    cn = torch.zeros(B, C, D); ct = torch.zeros(B, C, dtype=torch.long); cm = torch.zeros(B, C)
    cp = torch.zeros(B, C, dtype=torch.long); cv = torch.zeros(B, C, dtype=torch.long)
    ps = torch.zeros(B, L, dtype=torch.long)
    g = torch.zeros(B, G); pt = torch.zeros(B, L, dtype=torch.long); pm = torch.zeros(B, L)
    for b, it in enumerate(items):
        f = it["f"]; c = f["cand_num"].shape[0]; l = len(f["prog_toks"])
        cn[b, :c] = torch.from_numpy(f["cand_num"]); ct[b, :c] = torch.from_numpy(f["cand_tok"]); cm[b, :c] = 1
        cp[b, :c] = torch.from_numpy(f["cand_tok_prod"]); cv[b, :c] = torch.from_numpy(f["cand_tok_prev"])
        g[b] = torch.from_numpy(f["glob"]); pt[b, :l] = torch.from_numpy(f["prog_toks"]); pm[b, :l] = 1
        ls = len(f["prog_sys"]); ps[b, :ls] = torch.from_numpy(f["prog_sys"])
    a = torch.tensor([it["a"] for it in items], dtype=torch.long)
    inputs = (cn, ct, cm, g, pt, pm, cp, cv, ps)
    if "prior" in items[0]["f"]:
        pri = torch.zeros(B, C)
        for b, it in enumerate(items):
            pv = it["f"]["prior"]; pri[b, :len(pv)] = torch.from_numpy(pv)
        inputs = inputs + (pri,)
    old_logp = torch.tensor([it["logp"] for it in items], dtype=torch.float32)
    adv = torch.tensor([it["adv"] for it in items], dtype=torch.float32)
    ret = torch.tensor([it["ret"] for it in items], dtype=torch.float32)
    v_old = torch.tensor([it["v"] for it in items], dtype=torch.float32)
    return inputs, a, old_logp, adv, ret, v_old


def ppo_update(model, opt, items, hp, ref_model=None, value_only=False):
    """ref_model: frozen BC policy; adds kl_coef * KL(pi_ref || pi) (keeps PPO near the rule prior).
    value_only: critic warm-up after BC init (policy/entropy terms off)."""
    stats = Counter(); n_mb = 0
    advs = np.asarray([it["adv"] for it in items]); m, s = advs.mean(), advs.std() + 1e-8
    for it in items:
        it["adv"] = (it["adv"] - m) / s
    for _ in range(hp["epochs"]):
        random.shuffle(items)
        for k in range(0, len(items), hp["minibatch"]):
            mb = items[k:k + hp["minibatch"]]
            inputs, a, old_logp, adv, ret, v_old = collate(mb)
            logits, v = model(*inputs)
            logp_all = torch.log_softmax(logits, dim=-1)
            logp = logp_all.gather(1, a.unsqueeze(1)).squeeze(1)
            p_all = logp_all.exp()
            ent = -(torch.where(inputs[2] > 0, p_all * logp_all, torch.zeros_like(p_all))).sum(1).mean()
            ratio = torch.exp(logp - old_logp)
            if hp.get("algo") == "a2c":
                ploss = -(logp * adv).mean()          # vanilla advantage actor-critic
            else:
                pg1 = ratio * adv; pg2 = torch.clamp(ratio, 1 - hp["clip"], 1 + hp["clip"]) * adv
                ploss = -torch.min(pg1, pg2).mean()
            # PPO value clipping: bound value change per update -> prevents the critic from diverging
            if hp.get("algo") == "a2c":
                vloss = 0.5 * ((v - ret) ** 2).mean()
            else:
                vclip = float(hp.get("vclip", 0.5))
                v_c = v_old + torch.clamp(v - v_old, -vclip, vclip)
                vloss = 0.5 * torch.max((v - ret) ** 2, (v_c - ret) ** 2).mean()
            kl_ref = torch.zeros(())
            if ref_model is not None and hp.get("kl_coef", 0) > 0:
                with torch.no_grad():
                    ref_lp, _ = ref_model(*inputs)
                    ref_lp = torch.log_softmax(ref_lp, dim=-1)
                valid = inputs[2] > 0
                kl_ref = torch.where(valid, ref_lp.exp() * (ref_lp - logp_all), torch.zeros_like(ref_lp)).sum(1).mean()
            kl_prior = torch.zeros(())
            if hp.get("kl_prior_coef", 0) > 0 and len(inputs) > 9:
                # KL(pi || pi_rule): keep the residual policy near the rule prior where the prior is confident
                pri_lp = torch.log_softmax(inputs[9].masked_fill(inputs[2] <= 0, -1e9), dim=-1)
                kl_prior = torch.where(inputs[2] > 0, p_all * (logp_all - pri_lp), torch.zeros_like(p_all)).sum(1).mean()
            if value_only:
                loss = hp["vf_coef"] * vloss
            else:
                loss = ploss + hp["vf_coef"] * vloss - hp["ent_coef"] * ent + hp.get("kl_coef", 0) * kl_ref + hp.get("kl_prior_coef", 0) * kl_prior
            opt.zero_grad(); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), hp["max_grad_norm"])
            opt.step()
            with torch.no_grad():
                approx_kl = ((ratio - 1) - torch.log(ratio)).mean().item()
                clipfrac = ((ratio - 1).abs() > hp["clip"]).float().mean().item()
            stats.update(ploss=ploss.item(), vloss=vloss.item(), entropy=ent.item(),
                         approx_kl=approx_kl, clipfrac=clipfrac, kl_ref=float(kl_ref), kl_prior=float(kl_prior))
            n_mb += 1
    return {k: v / max(n_mb, 1) for k, v in stats.items()}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--rl-config", required=True)
    ap.add_argument("--vocab", required=True)
    ap.add_argument("--init-policy", default=None)
    ap.add_argument("--max-updates", type=int, default=0)
    args = ap.parse_args(argv)

    with open(args.rl_config) as f:
        cfg = json.load(f)
    hp = dict(DEFAULTS); hp.update({k: cfg[k] for k in DEFAULTS if k in cfg})
    random.seed(hp["seed"]); np.random.seed(hp["seed"]); torch.manual_seed(hp["seed"])
    torch.set_num_threads(int(cfg.get("learner_threads", 4)))

    vocab = StatusVocab.load(args.vocab)
    rl_dir = os.path.join(args.workdir, "rl")
    roll_dir = os.path.join(rl_dir, "rollouts"); done_dir = os.path.join(roll_dir, "consumed")
    os.makedirs(done_dir, exist_ok=True)
    policy_path = os.path.join(rl_dir, "policy.pt")

    model = SharedScorerPolicy(len(vocab), hp["emb_dim"], hp["hidden"])
    version = 0
    if args.init_policy:
        ck = torch.load(args.init_policy, map_location="cpu", weights_only=False)
        model.load_state_dict(ck["state_dict"]); version = ck.get("version", 0)
    if cfg.get("residual") and not args.init_policy:
        # f_theta starts at exactly 0 -> initial policy == rule prior
        torch.nn.init.zeros_(model.scorer[-1].weight); torch.nn.init.zeros_(model.scorer[-1].bias)
    ref_model = None
    if args.init_policy and float(cfg.get("kl_coef", 0)) > 0:
        from kafl_fuzzer.rl.policy import load_policy
        ref_model, _, _ = load_policy(args.init_policy)
        for p_ in ref_model.parameters():
            p_.requires_grad_(False)
    hp["kl_prior_coef"] = float(cfg.get("kl_prior_coef", 0))
    hp["algo"] = cfg.get("algo", "ppo")
    if hp["algo"] == "a2c":            # A2C: single pass over the fresh batch, no minibatching
        hp["epochs"] = 1; hp["minibatch"] = hp["batch_steps"] * 4
    hp["kl_coef"] = float(cfg.get("kl_coef", 0)); hp["value_warmup_updates"] = int(cfg.get("value_warmup_updates", 0))
    opt = torch.optim.Adam(model.parameters(), lr=hp["lr"])
    save_policy(model, policy_path, version, {"hp": hp})
    with open(os.path.join(rl_dir, "learner_hparams.json"), "w") as f:
        json.dump({"hp": hp, "rl_config": cfg, "vocab_size": len(vocab)}, f, indent=1)

    log_path = os.path.join(rl_dir, "train_log.csv")
    fields = ["time", "version", "steps", "episodes", "total_steps", "mean_ep_reward", "mean_step_reward",
              "entropy", "approx_kl", "clipfrac", "vloss", "ploss", "explained_var", "staleness_mean",
              "staleness_max", "steps_per_sec", "infer_frac", "reward_std", "kl_ref", "kl_prior"] + ["op_" + o for o in OPS]
    new = not os.path.exists(log_path)
    logf = open(log_path, "a", newline="")
    w = csv.DictWriter(logf, fieldnames=fields)
    if new:
        w.writeheader()

    pending_eps, pending_files = [], []
    rstd = RunningStd()
    total_steps = 0
    t_last = time.time()
    infer_time = 0.0
    updates = 0
    consumed_names = set()
    while True:
        files = sorted(f for f in glob.glob(os.path.join(roll_dir, "*.pt"))
                       if f not in pending_files and os.path.basename(f) not in consumed_names)
        for p in files:
            try:
                d = torch.load(p, map_location="cpu", weights_only=False)
            except Exception:
                continue  # file may be mid-write; retry next sweep
            pending_eps.extend(d["episodes"]); pending_files.append(p)
            infer_time += d.get("infer_time", 0.0)
        n_steps = sum(len(e["steps"]) for e in pending_eps)
        if n_steps < hp["batch_steps"]:
            time.sleep(2)
            continue

        # update running reward std on this batch's raw rewards, then scale (no clip)
        rstd.update([s["r"] for e in pending_eps for s in e["steps"]])
        sc = rstd.std
        items, ep_rewards, ops, stale = [], [], Counter(), []
        for e in pending_eps:
            ep_raw = sum(s["r"] for s in e["steps"])
            e_scaled = {"steps": [dict(st, r=st["r"]/sc) for st in e["steps"]],
                        "version": e["version"], "bootstrap_v": e.get("bootstrap_v", 0.0)}
            adv, ret = gae(e_scaled, hp["gamma"], hp["lam"])
            ep_rewards.append(ep_raw)
            stale.append(version - e["version"])
            for s, a_, r_ in zip(e_scaled["steps"], adv, ret):
                items.append({"f": s["f"], "a": s["a"], "logp": s["logp"], "adv": float(a_),
                              "ret": float(r_), "v": s["v"]})
                ops[s["op"]] += 1
        vals = np.asarray([it["v"] for it in items]); rets = np.asarray([it["ret"] for it in items])
        ev = float(1 - np.var(rets - vals) / (np.var(rets) + 1e-8))
        model.train()
        # anneal the pull toward the rule prior to 0: rule gives the start, PPO owns the rest
        ka = int(cfg.get("kl_anneal_steps", 0))
        k0 = float(cfg.get("kl_coef", 0)); kf = float(cfg.get("kl_floor", 0))
        hp["kl_coef"] = (kf + (k0 - kf) * max(0.0, 1 - total_steps / ka)) if ka else k0
        st = ppo_update(model, opt, items, hp, ref_model, value_only=updates < hp["value_warmup_updates"])
        model.eval()
        version += 1
        save_policy(model, policy_path, version, {"hp": hp})
        if version % 10 == 0:
            save_policy(model, os.path.join(rl_dir, "policy_v%05d.pt" % version), version, {"hp": hp})
        total_steps += len(items)
        now = time.time()
        row = {"time": now, "version": version, "steps": len(items), "episodes": len(pending_eps),
               "total_steps": total_steps, "mean_ep_reward": float(np.mean(ep_rewards)),
               "mean_step_reward": float(np.mean([s["r"] for e in pending_eps for s in e["steps"]])),
               "explained_var": ev, "staleness_mean": float(np.mean(stale)), "staleness_max": int(np.max(stale)),
               "steps_per_sec": len(items) / max(now - t_last, 1e-6), "infer_frac": infer_time / max(now - t_last, 1e-6), "reward_std": sc}
        row.update(st)
        for o in OPS:
            row["op_" + o] = ops[o] / max(len(items), 1)
        w.writerow(row); logf.flush()
        t_last = now; infer_time = 0.0
        for p in pending_files:
            consumed_names.add(os.path.basename(p))
            try:
                os.unlink(p)   # delete consumed rollouts (they filled the disk: ~6 GB per training run)
            except OSError:
                pass  # already removed; name is recorded so it won't be reloaded
        pending_eps, pending_files = [], []
        updates += 1
        if (args.max_updates and updates >= args.max_updates) or (hp["total_steps"] and total_steps >= hp["total_steps"]):
            break


if __name__ == "__main__":
    main()
