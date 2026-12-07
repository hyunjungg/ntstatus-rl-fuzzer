| arm | auc | e3 | e6 | fe | s1 | s2 |
|---|---|---|---|---|---|---|
| rule | 34215 | 33038 | 35232 | 37130 | 245 | 0.68 |
| random | 30465 | 29893 | 31071 | 32947 | 226 | 0.29 |
| ppo_res | 31489 | 29361 | 32776 | 34188 | 296 | 0.69 |
ppo_res - rule: auc -2726 [-9775, +1954]; fe -2942 [-10179, +2153]; s1 +50 [+36, +70]; s2 +0.00 [-0.03, +0.02]
ppo_res - random: auc +1024 [-453, +2255]; fe +1241 [-409, +2552]; s1 +70 [+53, +89]; s2 +0.39 [+0.36, +0.42]
rule - random: auc +3750 [-213, +11156]; fe +4183 [-356, +11677]; s1 +20 [+8, +29]; s2 +0.39 [+0.37, +0.41]
per-seed final: {'rule': [np.float64(34.2), np.float64(44.7), np.float64(32.5)], 'random': [np.float64(32.7), np.float64(33.2), np.float64(33.0)], 'ppo_res': [np.float64(32.5), np.float64(34.5), np.float64(35.6)]}
runs/eval_long/rule/seed1    new_edges= 68030 depth=72% syscalls=350 top10=46% median/sys=7 p90/sys=491
runs/eval_long/rule/seed2    new_edges= 99493 depth=80% syscalls=346 top10=48% median/sys=10 p90/sys=673
runs/eval_long/rule/seed3    new_edges= 68649 depth=70% syscalls=343 top10=43% median/sys=9 p90/sys=477
runs/eval_long/random/seed1  new_edges= 68763 depth=73% syscalls=362 top10=39% median/sys=11 p90/sys=533
runs/eval_long/random/seed2  new_edges= 65828 depth=70% syscalls=359 top10=41% median/sys=15 p90/sys=470
runs/eval_long/random/seed3  new_edges= 67792 depth=72% syscalls=358 top10=35% median/sys=13 p90/sys=615
runs/eval_long/ppo_res/seed1 new_edges= 70986 depth=68% syscalls=354 top10=42% median/sys=11 p90/sys=537
runs/eval_long/ppo_res/seed2 new_edges= 72121 depth=73% syscalls=357 top10=40% median/sys=17 p90/sys=473
runs/eval_long/ppo_res/seed3 new_edges= 74293 depth=73% syscalls=352 top10=44% median/sys=14 p90/sys=472
