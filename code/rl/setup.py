import json
import logging
import os

from kafl_fuzzer.rl.status import StatusVocab, default_bootstrap_vocab
from kafl_fuzzer.rl.features import Featurizer
from kafl_fuzzer.rl.strategies import make_strategy
from kafl_fuzzer.rl.episode import EpisodeRunner

logger = logging.getLogger(__name__)


def load_rl_config(path):
    if not path:
        return {}
    with open(path) as f:
        return json.load(f)


def make_episode_runner(logic, worker, config):
    cfg = load_rl_config(config.rl_config)
    if config.status_vocab:
        vocab = StatusVocab.load(config.status_vocab)
    else:
        vocab = default_bootstrap_vocab()
        logger.warning("No --status-vocab given: using pre-pilot bootstrap vocab (smoke tests only)")
    seed = int(cfg.get("seed", 0)) * 1000 + int(worker.pid)
    policy_path = config.policy_path or os.path.join(config.workdir, "rl", "policy.pt")
    strategy = make_strategy(config.mutation_strategy, cfg, vocab, seed,
                             workdir=config.workdir, pid=worker.pid, policy_path=policy_path)
    fz = Featurizer(vocab, cfg.get("feature_mode", "full"), seed)
    runner = EpisodeRunner(logic, worker, strategy, fz, logic.mutation_manager, cfg,
                           config.bitmap_size, config.workdir, worker.pid)
    # record the effective configuration once per worker
    d = os.path.join(config.workdir, "rl")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "worker_%02d_config.json" % worker.pid), "w") as f:
        json.dump({"strategy": config.mutation_strategy, "rl_config": cfg, "seed": seed,
                   "vocab_size": len(vocab), "vocab_meta": vocab.meta, "policy_path": policy_path,
                   "syscall_pool": config.syscall_pool}, f, indent=1)
    return runner
