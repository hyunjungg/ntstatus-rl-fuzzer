"""DQN learner over variable candidate sets (comparison baseline for PPO, 11-29).

Q(s, a) = SharedScorerPolicy scorer output for candidate a (value head unused).
Transitions come from the same actor rollouts (episodes of T steps); s' = next step's features
in the episode. Episode end (T-step truncation / termination) is treated as terminal.
Double DQN target, Huber loss, target net hard-sync, uniform replay, rewards scaled by running std.
"""
import argparse, csv, glob, json, os, random, time
from collections import Counter, deque
import numpy as np
import torch
import torch.nn.functional as F
from kafl_fuzzer.rl.policy import SharedScorerPolicy, save_policy
from kafl_fuzzer.rl.learner import collate, RunningStd, OPS
from kafl_fuzzer.rl.status import StatusVocab


def q_values(model, items):
    inputs, *_ = collate(items)
    q, _ = model(*inputs)
    return q, inputs[2]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True); ap.add_argument("--rl-config", required=True)
    ap.add_argument("--vocab", required=True); ap.add_argument("--init-policy", default=None)
    args = ap.parse_args(argv)
    cfg = json.load(open(args.rl_config))
    seed = int(cfg.get("seed", 0)); random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    torch.set_num_threads(int(cfg.get("learner_threads", 4)))
    gamma = float(cfg.get("gamma", 0.99)); lr = float(cfg.get("lr", 3e-4))
    batch = int(cfg.get("dqn_batch", 256)); replay_ratio = float(cfg.get("dqn_replay_ratio", 1.0))
    buf = deque(maxlen=int(cfg.get("dqn_buffer", 100000))); sync = int(cfg.get("dqn_target_sync", 500))
    total = int(cfg.get("total_steps", 1000000)); batch_steps = int(cfg.get("batch_steps", 2048))
    vocab = StatusVocab.load(args.vocab)
    rl_dir = os.path.join(args.workdir, "rl"); roll_dir = os.path.join(rl_dir, "rollouts")
    os.makedirs(roll_dir, exist_ok=True); policy_path = os.path.join(rl_dir, "policy.pt")
    model = SharedScorerPolicy(len(vocab), int(cfg.get("emb_dim", 8)), int(cfg.get("hidden", 64)))
    target = SharedScorerPolicy(len(vocab), int(cfg.get("emb_dim", 8)), int(cfg.get("hidden", 64)))
    target.load_state_dict(model.state_dict()); target.eval()
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    version = 0; save_policy(model, policy_path, version, {"algo": "dqn"})
    logf = open(os.path.join(rl_dir, "train_log.csv"), "a", newline="")
    fields = ["time", "version", "steps", "episodes", "total_steps", "mean_ep_reward", "mean_step_reward",
              "qloss", "q_mean", "reward_std", "grad_steps"] + ["op_" + o for o in OPS]
    w = csv.DictWriter(logf, fieldnames=fields); w.writeheader()
    rstd = RunningStd(); seen = set(); pending = []; total_steps = 0; gsteps = 0
    while total_steps < total:
        files = sorted(f for f in glob.glob(os.path.join(roll_dir, "*.pt")) if os.path.basename(f) not in seen)
        for p in files:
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
                nxt = st[t + 1]["f"] if t + 1 < len(st) else None
                buf.append({"f": s["f"], "a": s["a"], "r": s["r"] / sc, "nf": nxt})
                ops[s["op"]] += 1
        total_steps += n_new
        n_upd = max(1, int(replay_ratio * n_new / batch)); L = []; Qm = []
        model.train()
        for _ in range(n_upd):
            mb = random.sample(buf, min(batch, len(buf)))
            items = [{"f": x["f"], "a": x["a"], "logp": 0., "adv": 0., "ret": 0., "v": 0.} for x in mb]
            q, _ = q_values(model, items)
            a = torch.tensor([x["a"] for x in mb])
            qa = q.gather(1, a[:, None]).squeeze(1)
            tgt = torch.tensor([x["r"] for x in mb], dtype=torch.float32)
            nidx = [i for i, x in enumerate(mb) if x["nf"] is not None]
            if nidx:
                nitems = [{"f": mb[i]["nf"], "a": 0, "logp": 0., "adv": 0., "ret": 0., "v": 0.} for i in nidx]
                with torch.no_grad():
                    qn_online, mask = q_values(model, nitems)
                    qn_online = qn_online.masked_fill(mask <= 0, -1e9)
                    a_star = qn_online.argmax(1)                       # double DQN: online selects
                    qn_tgt, _ = q_values(target, nitems)
                    tgt[nidx] += gamma * qn_tgt.gather(1, a_star[:, None]).squeeze(1)
            loss = F.smooth_l1_loss(qa, tgt)
            opt.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 10.0); opt.step()
            gsteps += 1; L.append(loss.item()); Qm.append(qa.mean().item())
            if gsteps % sync == 0:
                target.load_state_dict(model.state_dict())
        model.eval(); version += 1
        save_policy(model, policy_path, version, {"algo": "dqn"})
        row = {"time": time.time(), "version": version, "steps": n_new, "episodes": len(pending),
               "total_steps": total_steps, "mean_ep_reward": float(np.mean(ep_r)),
               "mean_step_reward": float(np.mean([s["r"] for e in pending for s in e["steps"]])),
               "qloss": float(np.mean(L)), "q_mean": float(np.mean(Qm)), "reward_std": sc, "grad_steps": gsteps}
        for o in OPS: row["op_" + o] = ops[o] / max(n_new, 1)
        w.writerow(row); logf.flush(); pending = []


if __name__ == "__main__":
    main()
