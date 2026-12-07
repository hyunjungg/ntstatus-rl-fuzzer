# C3 보고 — v5 학습 (2026-11-24)

## 설정 (research_log.md 2026-11-24 항목)
- type json v5(포인터 302개·PHANDLE 23종 수정), NtFilterToken·NtSetContextThread 제외, train 풀 364.
- 생성자 템플릿 32종(VM 검증) + 객체 종류 매칭 INSERT_PRODUCER, 생성자 시드 93개(모든 arm), ReturnLength 힌트.
- 보상: log1p(전역 신규 edge)/10 + 희귀도 top4(λ=0.02) + **aligned shaping** β=0.05 (행동 전후 존재 호출의 Δ#ok), crash 보너스 0.
- 행동 제약: 길이≥8이면 추가 금지, 길이≤4면 REMOVE 금지. ent_coef 0.05. 각 1M 스텝 × 3변형 × 학습시드 3, 3 worker.
- 인프라: 주기적 QEMU 재시작 비활성화(시드1 학습 중 SIGABRT로 worker 손실 → 시드2부터 적용).

## 결과 (마지막 10 업데이트 평균)
| 변형 | 시드 | wall | entropy | explained_var | MUTATE | MUTATE_HANDLE | INSERT_PRODUCER | ADD_CALL | INSERT | REMOVE |
|---|---|---|---|---|---|---|---|---|---|---|
| ppo | 1 | 116분 | 2.29 | 0.33 | 0.38 | 0.04 | 0.13 | 0.22 | 0.09 | 0.15 |
| ppo | 2 | 85분 | 1.81 | 0.46 | 0.16 | 0.02 | 0.14 | 0.17 | 0.11 | 0.40 |
| ppo | 3 | 78분 | 2.08 | 0.36 | 0.27 | 0.03 | 0.15 | 0.26 | 0.05 | 0.24 |
| ppo_g0 | 1 | 55분 | 2.61 | 0.13 | 0.63 | 0.06 | 0.09 | 0.15 | 0.05 | 0.03 |
| ppo_g0 | 2 | 55분 | 2.39 | 0.19 | 0.57 | 0.10 | 0.11 | 0.13 | 0.03 | 0.06 |
| ppo_g0 | 3 | 62분 | 2.19 | 0.16 | 0.64 | 0.09 | 0.07 | 0.15 | 0.04 | 0.02 |
| ppo_nostatus | 1 | 96분 | 2.97 | 0.20 | 0.39 | 0.05 | 0.07 | 0.21 | 0.11 | 0.16 |
| ppo_nostatus | 2 | 65분 | 2.63 | 0.17 | 0.28 | 0.07 | 0.08 | 0.23 | 0.10 | 0.24 |
| ppo_nostatus | 3 | 74분 | 2.61 | 0.08 | 0.22 | 0.09 | 0.06 | 0.22 | 0.16 | 0.25 |

## 관찰
- 9개 모두 붕괴 없음(entropy 1.8~3.0, 길이 6~7). 핸들 행동 유지(INSERT_PRODUCER: ppo 13~15%, g0 7~11%, nostatus 6~8%), v4(0%)와 대조.
- explained_var: ppo 0.33~0.46 > nostatus 0.08~0.20 → 상태 특징이 보상 예측에 기여.
- 순차성(γ)이 행동을 바꿈: ppo는 "실패 호출 삭제 → 생성자 삽입" 수리 전략(REMOVE 15~40%), g0는 MUTATE 위주(REMOVE 2~6%).
- 학습 시드 간 정책 차이 큼(ppo s2 REMOVE 40% vs s1 15%) → 평가 분산 클 것.
- 수정된 해킹: break-then-fix(target shaping), 길이 축소 수렴 — results/research_notes.md 7·8번.
- 한계: 시드1 학습 3개는 worker 일부 손실 상태로 완료(스텝 수 동일), 학습 중 보상·행동공간 재수정 다수(research_log.md 기록).

## 다음
평가 14:19 자동 시작: 6 arm × 3시드 × 3h(평가 시드 s ↔ 학습 시드 s 정책) + held-out ppo/random × 3, 3 VM 동시 ~24h.
