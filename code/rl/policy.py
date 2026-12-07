"""Shared-scorer actor-critic for variable-size candidate sets.

score(cand) = MLP([cand_num, E(cand_tok), E(cand_tok_prod), E(cand_tok_prev), glob, mean_j E(prog_tok_j)])
              -> softmax over candidates
V(s)        = MLP([glob, mean_j E(prog_tok_j)])
"""
import torch
import torch.nn as nn

from kafl_fuzzer.rl.features import CAND_DIM, GLOB_DIM, N_SYS


class SharedScorerPolicy(nn.Module):
    def __init__(self, vocab_size, emb_dim=8, hidden=64, sys_emb_dim=8):
        super().__init__()
        self.emb = nn.Embedding(vocab_size, emb_dim)
        self.sys_emb = nn.Embedding(N_SYS, sys_emb_dim)   # per-call syscall identity (actor+critic)
        d_ctx = GLOB_DIM + emb_dim + sys_emb_dim
        self.scorer = nn.Sequential(
            nn.Linear(CAND_DIM + 3 * emb_dim + d_ctx, hidden), nn.Tanh(),
            nn.Linear(hidden, hidden), nn.Tanh(),
            nn.Linear(hidden, 1))
        self.value = nn.Sequential(
            nn.Linear(d_ctx, hidden), nn.Tanh(),
            nn.Linear(hidden, hidden), nn.Tanh(),
            nn.Linear(hidden, 1))
        self.config = dict(vocab_size=vocab_size, emb_dim=emb_dim, hidden=hidden, sys_emb_dim=sys_emb_dim)

    def context(self, glob, prog_toks, prog_mask, prog_sys, detach_emb=False):
        # glob [B,G], prog_toks/prog_sys [B,L], prog_mask [B,L]
        denom = prog_mask.sum(1, keepdim=True).clamp(min=1.0)
        et = self.emb(prog_toks); st = self.sys_emb(prog_sys)
        if detach_emb:            # critic sees embeddings as fixed features -> stable value target
            et = et.detach(); st = st.detach()
        e = (et * prog_mask.unsqueeze(-1)).sum(1) / denom
        se = (st * prog_mask.unsqueeze(-1)).sum(1) / denom
        return torch.cat([glob, e, se], dim=-1)

    def forward(self, cand_num, cand_tok, cand_mask, glob, prog_toks, prog_mask, cand_tok_prod, cand_tok_prev, prog_sys, prior=None):
        """Batched: cand_* [B,C,...], masks 1=valid. Returns logits [B,C] (masked = -1e9), values [B]."""
        ctx = self.context(glob, prog_toks, prog_mask, prog_sys)              # actor context
        B, C = cand_tok.shape
        x = torch.cat([cand_num, self.emb(cand_tok), self.emb(cand_tok_prod), self.emb(cand_tok_prev),
                       ctx.unsqueeze(1).expand(B, C, ctx.shape[-1])], dim=-1)
        logits = self.scorer(x).squeeze(-1)
        if prior is not None:          # residual policy: pi ∝ pi_rule · exp(f_theta)
            logits = logits + prior
        logits = logits.masked_fill(cand_mask <= 0, -1e9)  # finite: avoids 0*inf NaN in entropy grads
        vctx = self.context(glob, prog_toks, prog_mask, prog_sys, detach_emb=True)  # critic: stable input
        v = self.value(vctx).squeeze(-1)
        return logits, v

    def state_value(self, glob, prog_toks, prog_mask, prog_sys):
        return self.value(self.context(glob, prog_toks, prog_mask, prog_sys, detach_emb=True)).squeeze(-1)


def single_inputs(f):
    """Wrap one step's numpy features as a batch of 1."""
    cn = torch.from_numpy(f["cand_num"]).unsqueeze(0)
    ct = torch.from_numpy(f["cand_tok"]).unsqueeze(0)
    cm = torch.ones(ct.shape, dtype=torch.float32)
    g = torch.from_numpy(f["glob"]).unsqueeze(0)
    pt = torch.from_numpy(f["prog_toks"]).unsqueeze(0)
    pm = torch.ones(pt.shape, dtype=torch.float32)
    cp = torch.from_numpy(f["cand_tok_prod"]).unsqueeze(0)
    cv = torch.from_numpy(f["cand_tok_prev"]).unsqueeze(0)
    ps = torch.from_numpy(f["prog_sys"]).unsqueeze(0)
    return cn, ct, cm, g, pt, pm, cp, cv, ps


def save_policy(model, path, version, extra=None):
    import os
    tmp = path + ".tmp"
    torch.save({"state_dict": model.state_dict(), "config": model.config, "version": version,
                "extra": extra or {}}, tmp)
    os.replace(tmp, path)


def load_policy(path):
    ck = torch.load(path, map_location="cpu", weights_only=False)
    m = SharedScorerPolicy(**ck["config"])
    m.load_state_dict(ck["state_dict"])
    m.eval()
    return m, ck.get("version", 0), ck.get("extra", {})
