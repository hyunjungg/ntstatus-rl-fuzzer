# C3 보고 — 학습 v3 (NtFilterToken 제외, 2026-11-23)

## 조건
- type json: `22h2.22621.382_Types_26_Apr_noFilterToken.json` (NtFilterToken만 제거), train 풀 365.
- 보상·행동공간: v2와 동일 (rarity top-4 λ=0.02, Φ=유효 비율 β=0.05, ent_coef=0.05, 길이 밴드 2~8). 커밋 a580a80.
- 각 300k 스텝, 시드 1, 3 worker. 12:38~13:32.
- 이전 버전: v1 붕괴, v2 = NtFilterToken 포함(평가 일부 진행 후 폐기).

## 결과
| 변형 | 업데이트 | 스텝 | wall | ev(마지막10) | vloss | entropy | MUTATE | MUTATE_HANDLE | INSERT_PRODUCER | ADD_CALL | INSERT | REMOVE |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ppo | 132 | 301861 | 17분 | 0.23 | 0.84 | 3.19 | 0.43 | 0.04 | 0.03 | 0.14 | 0.22 | 0.13 |
| ppo_g0 | 129 | 300037 | 16분 | 0.22 | 0.39 | 3.34 | 0.62 | 0.06 | 0.02 | 0.12 | 0.08 | 0.10 |
| ppo_nostatus | 130 | 300038 | 16분 | 0.45 | 0.65 | 3.05 | 0.36 | 0.06 | 0.12 | 0.20 | 0.14 | 0.12 |

## 관찰
- 세 변형 모두 붕괴 없음(entropy ≈3 유지, 길이 상한 아래, ADD+INSERT 쏠림 없음).
- v2 대비 학습 wall-clock 2~3배 단축 — 느린 NtFilterToken(≈333 ms/호출) 제거 효과로 보임.
- 한계: 학습 시드 1, 평가 전 보상 재설계 다수(research_log.md 변경 이력), INSERT_PRODUCER 비율 낮음.

## 다음
평가 13:33 자동 시작: 본 평가 6 arm × 3시드 × 3h + held-out ppo/random × 3시드 (24 run, ~24h).
