| run | strategy | secs | execs | exec/s | edges | paths | crash/kasan/tmout | NT success | valid-call ratio | mean prog len |
|---|---|---|---|---|---|---|---|---|---|---|
| random | random | 1794 | 64074 | 35.7 | 15384 | 1392 | 0/28/5 | 0.081 | 0.185 | 3.8 |
| rule | rule | 1800 | 258618 | 143.7 | 20207 | 1379 | 0/31/4 | 0.206 | 0.369 | 3.0 |
| ppo | ppo | 1800 | 60741 | 33.7 | 15557 | 1388 | 0/41/8 | 0.095 | 0.223 | 3.8 |

### /home/hyunjung/work/Winkernel_RL/runs/smoke/random — episodes
- episodes 7752, steps 62016, s/episode 0.22, no-op 0.0%, terminated 0.0%
- op mix: MUTATE 49.2%, ADD_CALL 13.2%, REMOVE 12.0%, INSERT 9.5%, MUTATE_HANDLE 8.8%, INSERT_PRODUCER 7.4%
- mean step reward 35.260, Σcov_local 21848608, Σcov_global 18488, candidates mean 27.9 (capped 0.3%)
- program length at episode end: first 20% 4.5 → last 20% 4.4 (reward-hacking watch)

### /home/hyunjung/work/Winkernel_RL/runs/smoke/rule — episodes
- episodes 32083, steps 256664, s/episode 0.05, no-op 0.0%, terminated 0.0%
- op mix: MUTATE 91.1%, MUTATE_HANDLE 3.5%, INSERT_PRODUCER 2.8%, ADD_CALL 1.8%, INSERT 0.8%
- mean step reward 32.331, Σcov_local 82942669, Σcov_global 43842, candidates mean 22.5 (capped 0.9%)
- program length at episode end: first 20% 3.5 → last 20% 4.0 (reward-hacking watch)

### /home/hyunjung/work/Winkernel_RL/runs/smoke/ppo — episodes
- episodes 7182, steps 57456, s/episode 0.24, no-op 0.0%, terminated 0.0%
- op mix: MUTATE 47.9%, REMOVE 12.9%, ADD_CALL 12.4%, MUTATE_HANDLE 9.5%, INSERT 8.8%, INSERT_PRODUCER 8.5%
- mean step reward 39.049, Σcov_local 22416916, Σcov_global 19411, candidates mean 25.2 (capped 0.2%)
- program length at episode end: first 20% 4.5 → last 20% 4.3 (reward-hacking watch)
- learner: {"updates": 1, "last": {"version": "1", "total_steps": "512", "entropy": "3.2822311967611313", "approx_kl": "0.0005351901743329314", "clipfrac": "0.0", "vloss": "13950.600952148438", "explained_var": "0.00017847202643395121", "mean_ep_reward": "417.623267671131", "staleness_mean": "0.0"}}
