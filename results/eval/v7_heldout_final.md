# heldout: per-arm mean (n seeds)
| arm | n | auc | fe | s1 | s2 | s4 | xps |
|---|---|---|---|---|---|---|---|
| ppo | 3 | 15,258 | 16,768 | 4 | 0.11 | 15,285 | 299 |
| random | 3 | 14,774 | 16,357 | 3 | 0.04 | 14,672 | 298 |

# differences (bootstrap 95% CI over seeds, 10k)
ppo - random: auc +484 [-1837, +2806]; fe +411 [-2304, +2999]; s1 +1 [-1, +3]; s2 +0.072 [-0.012, +0.180]; s4 +613 [-1702, +2928]
