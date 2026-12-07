# 왜 rule의 커버리지가 높게 찍혔나 — PT 재생 + Ghidra 분석 (2026-11-29)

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
> - 12h rule 시드2의 큰 점프 입력 8개(+13.4k)는 재실행에서 1.4k만 재현(#603 하나), 나머지 0 → 아래의 "큰 점프 = 전역 부작용" 해석은 철회.
> - 체인 다양성 S1 vs 재실행 AUC (3h 21개): Spearman ρ = −0.43 [−0.69, −0.06].
> - 재실행 자체 노이즈: 같은 seed import 재실행이 실행마다 26.3k~29.3k (±1.5k).
> - 재실행하지 않은 실험(heldout·confirm·DQN·ablation)은 퍼징 중 집계 그대로. heldout 6개·DQN 3개는 재시작 0회.
> - 함수 단위(12h, 세 시드 모두 일관된 차이): rule은 NtQueryInformationToken 등 query switch 분기를 깊게(391~483 vs 115~233 주소), 대신 KeWaitForMultipleObjects·ExpGetProcessInformation 등을 놓침 — results/eval/replay_func_consistent.json.
>
> 아래 본문(2026-12-04 이전)은 퍼징 중 집계 기준의 기록으로 남겨 둠.


대상: 12h 평가 시드2 코퍼스(퍼징 중 bitmap edge: rule 44.7k, ppo_res 34.5k, random 33.2k).
방법: (1) `kafl cov`로 각 코퍼스를 PT 추적 재생(-ip0 커널 범위, worker별 KASLR 베이스는 hprintf 로그에서 회수, 1MB 초과 입력 2–3개 제외) → (2) trace의 커널 주소를 베이스로 빼서 RVA로 → (3) Ghidra 10.1.3 + Microsoft PDB(ntkrnlmp.pdb, 함수 4.9만 범위)로 함수 매핑. 스크립트: scripts/cov_replay.sh, cov_uniq.sh, cov_map.py; 결과: func_cov.csv, *_rva.npy.

## 1. 재생(결정적) 커버리지에서는 rule이 오히려 가장 적다
| arm | 퍼징 중 bitmap edge | 재생 trace 수 | 재생 커널 주소(고유) | 커버 함수 |
|---|---|---|---|---|
| rule | **44.7k** | 2,993 / 4,478 | 85.3k | 3,213 |
| ppo_res | 34.5k | 4,454 / 5,006 | **90.5k** | **3,408** |
| random | 33.2k | 4,744 / 5,265 | **90.8k** | 3,398 |
- rule 코퍼스를 다시 실행하면 ppo_res·random보다 커널 코드를 **덜** 실행함(주소 −6%, 함수 −6%).
- 함수 단위: rule만 커버 85개(1,323 주소) vs 다른 두 arm 모두 커버했는데 rule이 놓친 함수 228개(3,629 주소).

## 2. rule의 높은 edge 수는 소수의 timeout/KASAN 입력이 만든 "점프"
> **정정(2026-12-04)**: 이 절의 결론은 틀렸음. kAFL은 exit 종류별로 bitmap을 따로 두고, stats.csv의 edges(주 지표)는 **regular 노드의 new_bytes 합과 정확히 일치**함(12h 9개 run 모두 확인, 예: rule s2 44,702 = regular 44,702; timeout 36,413·kasan 18,378은 별도). 따라서 timeout/KASAN 입력은 주 지표에 들어가지 않으며 rule의 우위를 설명하지 못함. 올바른 분해는 results/eval/why_rule.md 참고.
- rule 시드2의 신규 bitmap 상위 기여 입력: payload 2768 (+15.4k, **timeout**), 2841 (+11.8k, **kasan**), 2053 (+7.9k), 2136 (+6.7k, **timeout**). 상위 2개만으로 +27k — rule과 다른 arm의 차이(≈10k)를 넘음.
- 이 입력들은 재생에서 trace가 나오지 않음(timeout/비결정적 실행) → 재현 불가능한 커버리지.
- 내용: NtCreateSymbolicLinkObject×4 + NtCreateMailslotFile + NtCopyFileChunk…, NtCreateProcessStateChange + NtCreateThreadEx×2 + NtResumeThread… — 새 스레드 실행/장시간 대기로 2초 하드 타임아웃까지 커널 백그라운드 경로를 대량 실행.
- rule만 커버한 함수도 대부분 **syscall과 무관한 백그라운드 경로**: ExpApplyPriorityBoost, MiTrimWorkingSet/MiTrimPte/MiComputeTrimAmount(작업집합 트리밍), MiLogPageAccess/MiResetAccessBitPte(페이지 접근 로그), KeSave/RestoreExtendedAndSupervisorState(컨텍스트 스위치) — 오래 도는 실행 중 스케줄러·메모리 관리자가 끼어든 흔적.
- rule이 실제 syscall 경로에서 더 깊게 간 곳도 있음: NtQueryInformationToken(393 vs 223/147), NtQueryInformationThread(93 vs 57/52), EtwSetPerformanceTraceInformation(124 vs 43/0) — INVALID_PARAMETER_N / 정보 클래스 규칙이 query 계열 분기를 잘 훑음.
- rule이 놓친 함수: 섹션/매핑(MiCreateSectionCommon, MiUnmapViewOfSection, MiFindEmptyAddressRangeDownTree), 레지스트리 알림(NtNotifyChangeMultipleKeys, CmpNotifyChangeKey), 전원(PopSetWatchdog, PopPowerRequest*), 아톰(RtlAddAtomToAtomTableEx), oplock/FsRtl — 생성자 체인이 필요한 객체 계열(ppo_res/random이 더 다양한 체인으로 도달).
  - **정정(2026-12-04)**: 세 코퍼스 모두 NtCreateSection*·NtNotifyChangeKey·NtCreateKey/NtOpenKey 호출이 0개이고, MiCreateSectionCommon(30/30 블록)·NtNotifyChangeMultipleKeys(42/42)는 ppo_res와 random이 완전히 같은 블록을 커버함 → 입력이 만든 경로가 아니라 재실행 중 다른 커널 활동(백그라운드)일 가능성이 높음. "체인으로 도달" 해석은 철회.

## 3. 측정상의 함의 (모든 arm 공통)
> **정정(2026-12-04)**: 아래 35–48%는 timeout/KASAN 전용 bitmap의 신규 바이트 비율이며 주 지표와 무관함.
- 전 arm·전 시드에서 신규 bitmap의 **35–48%가 timeout+KASAN 입력**에서 옴(3h·12h 모두). bitmap edge 수(=주 지표)는 재현 불가능한 장시간 실행의 노이즈를 크게 포함 → arm 간 차이 해석 시 주의. 특히 rule 시드2(44.7k)는 이 노이즈로 부풀려진 이상치.
- 제안: 보고서의 커버리지 비교에 "결정적 재생 커버리지(regular 입력, PT 재생)"를 보조 지표로 추가. 이 기준으로는 ppo_res ≈ random > rule.

## 한계
- 재생 성공률이 arm마다 다름(rule 67%, ppo_res 89%, random 90%) — rule은 timeout/kasan 비율이 높고, 재생 worker 1개가 정지해 강제 종료됨. 재생 실패분 중 regular 입력의 기여는 과소평가될 수 있음.
- 시드2 한 개만 분석(가장 큰 차이 시드). ntoskrnl만 추적(win32k 미포함; 코퍼스에 win32k syscall 0개).

## 4. 시스콜 단위 비교 — Ghidra 블록/디컴파일 (2026-12-04)
스크립트: scripts/ghidra_export_cfg.py, scripts/ghidra_export_decomp.py (Ghidra headless)
| 함수 | rule | ppo_res | random | 해석 |
|---|---|---|---|---|
| NtQueryInformationToken 블록(310) | **156** | 91 | 62 | rule이 정보 클래스를 고쳐 switch를 깊게 훑음 |
| └ 코퍼스 호출 / 성공 정보 클래스 수 | 59 / **19** | 47 / 6 | 40 / 3 | |
| └ switch case 진입(37 라벨) | **26** | 10 | 4 | |
| NtPowerInformation 블록(642) | 7 | **183** | 136 | ppo_res가 이 시스콜을 더 자주·다양하게 호출 |
| └ 코퍼스 호출 / 서로 다른 레벨 / 성공 레벨 | 6 / 4 / 0 | 64 / 37 / 9 | 36 / 16 / 5 | |
| ExpApplyPriorityBoost 블록(140) | 73 | 0 | 0 | rule timeout 입력의 스케줄러 경로 |
- 해석: rule은 실패 NTSTATUS가 가리키는 인자를 고쳐 query 시스콜의 switch 분기를 많이 열고, ppo_res는 rule이 거의 부르지 않은 시스콜을 엶. 전체 재실행 커버리지는 비슷(ppo_res +6%)하므로 깊이의 우열이 아니라 커버 위치의 차이로 해석. 함수 3개·시드 1개 사례 분석.
- 블록 커버리지는 PT trace 주소(분기 출발·도착)가 블록 범위에 있으면 커버로 판정.
