# C2 보고 — 스모크 (2026-11-23, random/rule/ppo × 30분, train 풀/train vocab)

원자료: `runs/smoke/`, 요약 `results/env/smoke_summary.md`.

## 작동 확인
| arm | 에피소드 | exec/s | NT success | 유효호출비율 | no-op | terminated |
|---|---|---|---|---|---|---|
| random | 7,752 | 35.7 | 8.1% | 0.185 | 0.0% | 0.0% |
| rule | 32,083 | 143.7 | **20.6%** | **0.369** | 0.0% | 0.0% |
| ppo | 7,182 | 33.7 | 9.5% | 0.223 | 0.0% | 0.0% |

- **6개 행동 모두 실제로 선택됨** (random op mix: MUTATE 49%, ADD_CALL 13%, REMOVE 12%, INSERT 9.5%, MUTATE_HANDLE 8.8%, INSERT_PRODUCER 7.4%).
- rule op mix는 MUTATE 91% (규칙이 _N→MUTATE(i,N)로 유도) + 핸들행동 6.3% — 규칙 의도대로 작동.
- 에피소드 루프·행동 적용·보상·로깅·PPO learner 소비·policy 핫리로드 전부 작동.
- no-op 0%, terminated 0% (스모크 중 BugCheck 없음).
- 프로그램 길이 안정(첫 20% 4.5 → 마지막 20% 4.3) → 보상 해킹 징후 없음.

## rule이 강한 베이스라인임을 확인
rule의 NT success 20.6%는 random 8.1%의 **2.5배**, 유효호출비율도 0.369 vs 0.185.
→ "상태 기반 규칙"만으로도 실패를 크게 줄임. ppo가 이걸 이겨야 의미 있다는 설계 의도에 부합.

## 🐛 발견·수정: learner 크래시 (커밋 2948dac)
learner가 배치가 찰 때까지 rollout 폴더를 반복 glob하면서 미소비 파일을 `pending_files`에 **중복** 추가 →
두 번째 move에서 `FileNotFoundError`로 learner 사망(policy v1에서 정지). 중복 제거 + move 실패 허용으로 수정, 테스트 통과.
본 학습 전에 스모크에서 발견.

## 보상 스케일 문제 (학습 전 수정)
증상: PPO value 학습 실패 — explained_var ≈ 0.0002, vloss ≈ 13,950.
원인(진단): **cov_local이 에피소드 첫 스텝에서 매우 큼**.
- cov_local = 에피소드 내 신규 edge. 에피소드 시작 시 local 집합이 비어 있어, **첫 실행에서 활성 edge 전부가 "신규"로 집계** (첫 스텝 cov_local 평균 **~2,300**).
- 결과 보상 분포: median 0, mean ~35, max 수천 (step reward = cov_local/Z + ...). 희소하고 값이 커서 value 타깃 학습이 안 됨.
- cov_global(전역 신규 edge)은 step당 평균 0.3으로 정상 — 이게 진짜 신호인데 cov_local에 묻힘.

수정안(택1, 내 추천 A):
- **A. cov_local을 "에피소드 첫 실행(baseline) 대비 신규"로 재정의.** 첫 행동의 실행을 baseline으로 삼아 local 집합을 채우고, 이후 스텝의 신규 edge만 보상. 첫 스텝 폭발 제거, 행동의 순증 기여만 반영. cov_global은 그대로. (명세 cov_local "에피소드마다 새로 시작"의 취지 유지하면서 시드 자체 커버리지 편향만 제거)
- B. 보상 정규화/clip (running mean-std 또는 tanh). 더 범용이나 명세 보상식에서 더 벗어남.

둘 다 모든 arm에 동일 적용(default 제외 — default는 RL 보상 안 씀). research_log.md 보상식 각주에 기록.

## 다음
1. 보상 스케일 수정(A 적용 시) → 10분 재스모크로 explained_var 개선 확인 → C2 마무리.
2. 이후 학습(ppo/ppo_g0/ppo_nostatus, total_steps=300k) 시작.

## 2026-11-23 후속: cov_local 길이 해킹 → cov_global 중심 보상 (적용, 커밋 98bc99e)
스모크4 증거: ADD_CALL 12%→52%, INSERT 8%→41%, MUTATE 52%→5%, MUTATE_HANDLE 11%→0%;
프로그램 길이 6.6→11.1; 에피소드 cov_local 455→1,201 증가, cov_global 38.5→0.2 붕괴.
새 보상: r = log1p(cov_global)/Z + β·shaping + c·crash, running std 스케일링 유지. cov_local은 로그만.

### (제안만, 미적용) cov_global이 너무 희소할 때의 보조 보너스: 희귀도 가중
- edge e의 누적 hit 수 N(e)를 worker별로 유지(이미 실행마다 edges_nz를 받으므로 카운터 배열 하나 추가).
- 스텝 보너스 = λ · Σ_{e ∈ 이번 실행 edges} 1/√N(e)  (N은 이번 실행 반영 후 값).
- 성질: 처음 보는 edge(N=1)는 1, 자주 본 edge는 0에 수렴 → "이미 본 코드 반복"으로 쌓기 어려움.
  단 Σ가 edge 개수에 비례하므로 **길이 해킹 위험이 cov_local보다는 작지만 0은 아님** →
  호출 수로 나누거나(per-call 평균) 상한을 두는 변형을 함께 검토해야 함.
- 검토 전에는 넣지 않음.
