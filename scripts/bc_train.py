#!/usr/bin/env python3
"""Behavior cloning: fit SharedScorerPolicy to rule's choices (cross-entropy over candidates).
Usage: bc_train.py BC_DIR OUT.pt [--epochs 5] [--hidden 64]
Reports held-out top-1 agreement with rule overall and per op."""
import sys, glob, random, argparse, collections, torch, numpy as np
sys.path.insert(0, "/home/hyunjung/work/Winkernel_RL/kAFL/kafl/fuzzer")
from kafl_fuzzer.rl.policy import SharedScorerPolicy, save_policy
from kafl_fuzzer.rl.learner import collate
from kafl_fuzzer.rl.status import StatusVocab
ap = argparse.ArgumentParser(); ap.add_argument("bc_dir"); ap.add_argument("out")
ap.add_argument("--epochs", type=int, default=5); ap.add_argument("--hidden", type=int, default=64)
ap.add_argument("--vocab", default="/home/hyunjung/work/Winkernel_RL/results/pilot/status_vocab_train.json")
ap.add_argument("--seed", type=int, default=0)
a = ap.parse_args(); random.seed(a.seed); torch.manual_seed(a.seed); torch.set_num_threads(6)
items = []
for p in sorted(glob.glob(f"{a.bc_dir}/*.pt")):
    for it in torch.load(p, weights_only=False):
        it.update(logp=0.0, adv=0.0, ret=0.0, v=0.0); items.append(it)
random.shuffle(items); n_val = max(len(items) // 10, 1)
val, tr = items[:n_val], items[n_val:]
print(f"samples {len(items)} (train {len(tr)}, val {len(val)}); ops {collections.Counter(i['op'] for i in items).most_common()}")
model = SharedScorerPolicy(len(StatusVocab.load(a.vocab)), 8, a.hidden)
opt = torch.optim.Adam(model.parameters(), lr=1e-3)
def evaluate():
    model.eval(); hit = collections.Counter(); tot = collections.Counter(); nll = 0
    with torch.no_grad():
        for k in range(0, len(val), 1024):
            mb = val[k:k + 1024]; inp, act, *_ = collate(mb)
            lg, _ = model(*inp); lp = torch.log_softmax(lg, -1)
            nll += -lp.gather(1, act[:, None]).sum().item()
            pred = lg.argmax(1)
            for it, p_, t_ in zip(mb, pred.tolist(), act.tolist()):
                tot[it["op"]] += 1; hit[it["op"]] += int(p_ in (it.get("tier") or [t_]))   # in expert's answer set
    model.train()
    return sum(hit.values()) / len(val), nll / len(val), {o: round(hit[o] / tot[o], 2) for o in tot}
for ep in range(a.epochs):
    random.shuffle(tr); L = 0; n = 0
    for k in range(0, len(tr), 256):
        mb = tr[k:k + 256]; inp, act, *_ = collate(mb); lg, _ = model(*inp)
        lp = torch.log_softmax(lg, -1)
        # multi-modal label: rule chooses uniformly within its best tier -> maximize total prob of that tier
        tgt = torch.zeros_like(lp, dtype=torch.bool)
        for b, it in enumerate(mb):
            for j in (it.get("tier") or [it["a"]]): tgt[b, j] = True
        loss = -torch.logsumexp(lp.masked_fill(~tgt, -1e9), -1).mean()
        opt.zero_grad(); loss.backward(); opt.step(); L += loss.item(); n += 1
    acc, nll, per = evaluate()
    print(f"epoch {ep+1}: train_ce {L/n:.3f} val_ce {nll:.3f} agree {acc:.3f} per-op {per}", flush=True)
save_policy(model, a.out, 0, {"bc": True, "val_top1": acc, "samples": len(items)})
print("saved", a.out)
