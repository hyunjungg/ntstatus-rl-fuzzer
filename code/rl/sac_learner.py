"""SAC-Discrete learner over variable candidate sets (Christodoulou 2019), comparison baseline (11-29).

actor: SharedScorerPolicy logits -> pi(a|s) (saved as policy.pt; actors sample from it like PPO).
critics: two SharedScorerPolicy scorers as Q1(s,a), Q2(s,a) + Polyak target copies.
Transitions from actor rollouts; s' = next step in the episode, episode end treated as terminal.
Temperature alpha auto-tuned to target entropy = target_ratio * log(#candidates) (per state).
"""
import argparse, csv, glob, json, os, random, time, copy
from collections import Counter, deque
import numpy as np
import torch
import torch.nn.functional as F
from kafl_fuzzer.rl.policy import SharedScorerPolicy, save_policy
from kafl_fuzzer.rl.learner import collate, RunningStd, OPS
from kafl_fuzzer.rl.status import StatusVocab


def fwd(model, items):
    inputs, *_ = collate(items)
    out, _ = model(*inputs)
    return out, inputs[2]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True); ap.add_argument("--rl-config", required=True)
    ap.add_argument("--vocab", required=True); ap.add_argument("--init-policy", default=None)
    args = ap.parse_args(argv)
    cfg = json.load(open(args.rl_config))
    seed = int(cfg.get("seed", 0)); random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    torch.set_num_threads(int(cfg.get("learner_threads", 4)))
    gamma = float(cfg.get("gamma", 0.99)); lr = float(cfg.get("lr", 3e-4)); tau = float(cfg.get("sac_tau", 0.005))
    batch = int(cfg.get("sac_batch", 256)); rr = float(cfg.get("sac_replay_ratio", 1.0))
    buf = deque(maxlen=int(cfg.get("sac_buffer", 100000))); tr = float(cfg.get("sac_target_entropy_ratio", 0.5))
    total = int(cfg.get("total_steps", 1000000)); batch_steps = int(cfg.get("batch_steps", 2048))
    V = len(StatusVocab.load(args.vocab)); E = int(cfg.get("emb_dim", 8)); H = int(cfg.get("hidden", 64))
    actor = SharedScorerPolicy(V, E, H); q1 = SharedScorerPolicy(V, E, H); q2 = SharedScorerPolicy(V, E, H)
    q1t = copy.deepcopy(q1).eval(); q2t = copy.deepcopy(q2).eval()
    log_alpha = torch.zeros(1, requires_grad=True)
    oa = torch.optim.Adam(actor.parameters(), lr=lr); oq = torch.optim.Adam(list(q1.parameters()) + list(q2.parameters()), lr=lr)
    oal = torch.optim.Adam([log_alpha], lr=lr)
    rl_dir = os.path.join(args.workdir, "rl"); roll_dir = os.path.join(rl_dir, "rollouts"); os.makedirs(roll_dir, exist_ok=True)
    policy_path = os.path.join(rl_dir, "policy.pt"); version = 0
    save_policy(actor, policy_path, version, {"algo": "sac"})
    logf = open(os.path.join(rl_dir, "train_log.csv"), "a", newline="")
    fields = ["time", "version", "steps", "episodes", "total_steps", "mean_ep_reward", "mean_step_reward",
              "qloss", "aloss", "alpha", "entropy", "reward_std", "grad_steps"] + ["op_" + o for o in OPS]
    w = csv.DictWriter(logf, fieldnames=fields); w.writeheader()
    rstd = RunningStd(); seen = set(); pending = []; total_steps = 0; gsteps = 0
    mk = lambda f: {"f": f, "a": 0, "logp": 0., "adv": 0., "ret": 0., "v": 0.}
    while total_steps < total:
        for p in sorted(f for f in glob.glob(os.path.join(roll_dir, "*.pt")) if os.path.basename(f) not in seen):
            try: d = torch.load(p, map_location="cpu", weights_only=False)
            except Exception: continue
            pending.extend(d["episodes"]); seen.add(os.path.basename(p))
            try: os.unlink(p)
            except OSError: pass
        n_new = sum(len(e["steps"]) for e in pending)
        if n_new < batch_steps:
            time.sleep(2); continue
        rstd.update([s["r"] for e in pending for s in e["steps"]]); sc = rstd.std
        ops = Counter(); ep_r = []
        for e in pending:
            st = e["steps"]; ep_r.append(sum(s["r"] for s in st))
            for t, s in enumerate(st):
                buf.append({"f": s["f"], "a": s["a"], "r": s["r"] / sc, "nf": st[t + 1]["f"] if t + 1 < len(st) else None})
                ops[s["op"]] += 1
        total_steps += n_new
        QL = []; AL = []; ENT = []
        actor.train(); q1.train(); q2.train()
        for _ in range(max(1, int(rr * n_new / batch))):
            mb = random.sample(buf, min(batch, len(buf)))
            items = [dict(mk(x["f"]), a=x["a"]) for x in mb]
            a = torch.tensor([x["a"] for x in mb]); alpha = log_alpha.exp().detach()
            tgt = torch.tensor([x["r"] for x in mb], dtype=torch.float32)
            nidx = [i for i, x in enumerate(mb) if x["nf"] is not None]
            if nidx:
                nit = [mk(mb[i]["nf"]) for i in nidx]
                with torch.no_grad():
                    lg, m = fwd(actor, nit); lp = torch.log_softmax(lg, -1); p_ = lp.exp()
                    qa, _ = fwd(q1t, nit); qb, _ = fwd(q2t, nit)
                    v = torch.where(m > 0, p_ * (torch.min(qa, qb) - alpha * lp), torch.zeros_like(p_)).sum(1)
                    tgt[nidx] += gamma * v
            Q1, m = fwd(q1, items); Q2, _ = fwd(q2, items)
            qloss = F.mse_loss(Q1.gather(1, a[:, None]).squeeze(1), tgt) + F.mse_loss(Q2.gather(1, a[:, None]).squeeze(1), tgt)
            oq.zero_grad(); qloss.backward(); torch.nn.utils.clip_grad_norm_(list(q1.parameters()) + list(q2.parameters()), 10.0); oq.step()
            lg, m = fwd(actor, items); lp = torch.log_softmax(lg, -1); p_ = lp.exp()
            with torch.no_grad():
                qmin = torch.min(fwd(q1, items)[0], fwd(q2, items)[0])
            aloss = torch.where(m > 0, p_ * (alpha * lp - qmin), torch.zeros_like(p_)).sum(1).mean()
            oa.zero_grad(); aloss.backward(); torch.nn.utils.clip_grad_norm_(actor.parameters(), 10.0); oa.step()
            ent = -torch.where(m > 0, p_ * lp, torch.zeros_like(p_)).sum(1).detach()
            tgt_ent = tr * torch.log(m.sum(1).clamp(min=2))
            alloss = (log_alpha * (ent - tgt_ent)).mean()
            oal.zero_grad(); alloss.backward(); oal.step()
            with torch.no_grad():
                for net, tn in ((q1, q1t), (q2, q2t)):
                    for pp, tp in zip(net.parameters(), tn.parameters()):
                        tp.mul_(1 - tau).add_(tau * pp)
            gsteps += 1; QL.append(qloss.item()); AL.append(aloss.item()); ENT.append(ent.mean().item())
        actor.eval(); version += 1; save_policy(actor, policy_path, version, {"algo": "sac"})
        row = {"time": time.time(), "version": version, "steps": n_new, "episodes": len(pending), "total_steps": total_steps,
               "mean_ep_reward": float(np.mean(ep_r)), "mean_step_reward": float(np.mean([s["r"] for e in pending for s in e["steps"]])),
               "qloss": float(np.mean(QL)), "aloss": float(np.mean(AL)), "alpha": float(log_alpha.exp()),
               "entropy": float(np.mean(ENT)), "reward_std": sc, "grad_steps": gsteps}
        for o in OPS: row["op_" + o] = ops[o] / max(n_new, 1)
        w.writerow(row); logf.flush(); pending = []


if __name__ == "__main__":
    main()
