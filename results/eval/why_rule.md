# 왜 rule의 커버리지가 높게 나왔나 (2026-12-04, 사후 분석)

> **갱신 (2026-12-05): 결론 — rule의 퍼징 중 커버리지 우위는 측정 인공물.**
> 30개 실행(3h main 7 arm × 3 시드, 12h rule/ppo_res/random × 3 시드)의 regular corpus 전체를 Intel PT로 재실행해 다시 측정함
> (scripts/replay_batch.sh → replay_decode.sh → replay_post.py → replay_cov_analysis.py; kAFL 패치 code/patches/kafl_cov_replay.patch;
> 결과 results/eval/replay_cov.json). 모든 실행에서 입력 100% 재실행, VM마다 첫 입력 3회 warm-up.
>
> | 3h (3 시드 평균) | 재실행 최종 edge | 재실행 AUC | 퍼징 중 edge |
> |---|---|---|---|
> | PPO-res | 54,460 | 48,470 | 30,249 |
> | random | 54,000 | 48,636 | 33,844 |
> | rule | 53,593 | 47,491 | 38,471 |
> | A2C / PPO / SAC | 52,170 / 51,413 / 51,099 | 46.6k / 46.4k / 46.2k | 33.4k / 36.2k / 35.2k |
> | LinUCB | 46,748 | 43,499 | 25,852 |
>
> - 재실행 AUC 차이 [95% CI]: PPO-res − rule +1.0k [−0.2, +2.1] (최종 edge +0.9k [+0.2, +1.5] 유의), rule − random −1.1k [−2.0, −0.2],
>   PPO/SAC/A2C − rule −0.9~−1.3k (유의), PPO − LinUCB +2.9k [+2.0, +3.7]. 12h: 모든 쌍 CI가 0 포함 (PPO-res 62.6k, rule 60.4k, random 59.3k).
> - 원인: kAFL의 QEMU "no-response" 재시작 직후 10분간 퍼징 중 edge가 대개 +5~13k 증가(재시작 없는 실행 0.1~1.2k) — results/eval/why_rule_restarts.json.
>   3h 21개 실행에서 퍼징 중 edge는 재시작 있음 40.3k vs 없음 29.0k, 재실행은 52.2k vs 51.8k. 재시작 없는 실행끼리 두 지표 r=0.92.
>   재시작 실행: rule 2/3, PPO 2/3, SAC 2/3, A2C·random 1/3, PPO-res·LinUCB 0/3. 12h는 rule 시드2만(퍼징 중 1위 44.7k → 재실행 최하위 53.9k).
> - 12h rule 시드2의 큰 증가 입력 8개(+13.4k)는 재실행에서 1.4k만 재현(#603 하나), 나머지 0 → 아래의 "큰 증가 = 전역 부작용" 해석은 철회.
> - 체인 다양성 S1 vs 재실행 AUC (3h 21개): Spearman ρ = −0.43 [−0.69, −0.06].
> - 재실행 자체 노이즈: 같은 seed import 재실행이 실행마다 26.3k~29.3k (±1.5k).
> - 재실행하지 않은 실험(heldout·confirm·DQN·ablation)은 퍼징 중 집계 그대로. heldout 6개·DQN 3개는 재시작 0회.
> - 함수 단위(12h, 세 시드 모두 일관된 차이): rule은 NtQueryInformationToken 등 query switch 분기를 깊게(391~483 vs 115~233 주소), 대신 KeWaitForMultipleObjects·ExpGetProcessInformation 등을 놓침 — results/eval/replay_func_consistent.json.
>
> 아래 본문(2026-12-04 이전)은 퍼징 중 집계 기준의 기록으로 남겨 둠.


스크립트: scripts/why_rule_steps.py(에피소드 로그), scripts/why_rule_corpus.py(corpus 귀속·상태), scripts/why_rule_jumps.py(큰 증가 분해).
결과 파일: results/eval/why_rule_{steps,corpus_main,corpus_eval_long,jumps_main,jumps_eval_long}.json, results/eval/coverage_decomp.json.

## 0. 측정 확인
- stats.csv edges(주 지표) = regular 노드 new_bytes 합 (timeout/kasan/crash는 별도 bitmap, 주 지표 미포함). 12h 9개 run에서 정확히 일치.

## 1. 커버리지 분해 (3h main, 3 시드 평균, 단위 k edge)
| arm | 초기 seed import | 작은 증가(입력당 ≤50) | 중간(50~500) | 큰 증가(>500) | 큰 증가 시드별 |
|---|---|---|---|---|---|
| rule | 17.5 | 5.0 | 6.2 | **9.7** | 11.2 / 14.4 / 3.5 |
| random | 18.0 | 5.1 | 5.8 | 4.9 | 1.7 / 1.5 / 11.5 |
| ppo | 17.5 | 5.1 | 5.5 | 8.1 | 12.5 / 1.8 / 9.9 |
| ppo_res | 18.0 | 5.0 | 4.9 | 2.3 | 1.9 / 1.7 / 3.3 |
| sac | 17.6 | 4.8 | 5.1 | 7.7 | 12.0 / 9.7 / 1.4 |
| a2c | 17.8 | 5.0 | 5.4 | 5.2 | 2.1 / 2.4 / 11.2 |
- 작은 증가: rule − 각 arm 차이 CI 모두 0 포함(−0.2~+0.1k).
- 큰 증가: rule − ppo_res +7.4k [+1.6, +12.0] 유의, 나머지는 CI가 0 포함(시드 편차 큼).
- 12h(rule/ppo_res/random): 작은 증가 6.4/6.7/6.8k(rule이 오히려 약간 낮음), 큰 증가 6.4/4.2/2.2k(rule 시드2 13.4k가 주도), 차이 CI 0 포함.

## 2. 큰 증가 입력의 성격 (3h, 상위 20개 입력)
| | rule | random | ppo | ppo_res | sac | a2c |
|---|---|---|---|---|---|---|
| 돌연변이 edge 중 상위 20개 비중 | 63% | 53% | 60% | 51% | 63% | 55% |
| 실행 시간 중앙값(상위20 / 전체) | 14.6 / 3.4ms | 12.0 / 3.4 | 15.1 / 3.4 | 15.4 / 3.2 | 13.5 / 3.9 | 12.6 / 3.8 |
| 전역 부작용 호출(성공) 포함 비율 | 68% | 50% | 60% | 40% | 60% | 82% |
- 전역 부작용 호출 = 스레드 생성·재개·대기, 타이머 해상도, 시스템 시간, 프로세스/스레드 상태 변경 등.
- 사례: rule s1 #2366(+3,091)은 마지막에 붙인 NtSystemDebugControl이 STATUS_DEBUGGER_INACTIVE로 실패했지만 같은 프로그램의 NtSetSystemTime이 성공. rule s2 #1614(+2,320)는 NtSetTimerResolution ×2 성공 + 실패한 NtFilterBootOption. → "변경된 호출"로 귀속하면 실패 경로처럼 보이지만 실제로는 전역 부작용이 백그라운드 경로를 끌어낸 것으로 보임.
- 귀속 방식(부모 대비 바뀐 호출의 상태)으로 나누면 rule 돌연변이 edge의 51%가 "바뀐 호출이 실패"한 입력에서 나옴(다른 arm 26~40%). 위 사례처럼 귀속이 부정확하므로 "실패 경로를 훑었다"는 해석은 하지 않음.

## 3. 처리량·행동 (에피소드 로그)
| arm | 3h step | 실행 중앙값 | 1k step당 신규 edge(에피소드 기준) | 에피소드 끝 성공 호출 비율 | 망가뜨림/step |
|---|---|---|---|---|---|
| rule | 1.87M | 1.1ms | 31.6 | 58% | 6.6% |
| random | 1.28M | 1.3ms | 37.6 | 25% | 14.7% |
| ppo | 1.31M | 1.4ms | 43.0 | 34% | 12.1% |
| ppo_res | 1.63M | 1.3ms | 21.4 | 47% | 7.2% |
| sac | 1.08M | 1.6ms | 51.0 | 34% | 14.6% |
| a2c | 1.05M | 1.6ms | 43.8 | 60% | 8.2% |
- rule은 step당 효율이 오히려 낮고(31.6 vs PPO 43, SAC 51) 실행 수가 많음.
- 처리량만으로는 큰 증가 빈도를 설명 못 함(ppo_res는 처리량 2위지만 큰 증가 최소). 큰 증가를 더 자주 얻은 원인은 미확정.

## 결론
- rule의 커버리지 우위는 꾸준한 탐색 능력이 아니라 드물게 일어나는 큰 증가에서 옴. 큰 증가는 느리고 전역 부작용이 있는 입력이 스케줄러·타이머·메모리 관리자 경로를 한꺼번에 여는 사건이며, 시드 편차가 arm 차이보다 큼 → 확인 실험에서 rule vs random/SAC 차이가 유의하지 않은 것과 일치.
