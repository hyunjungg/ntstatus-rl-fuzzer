# RL 환경 정의 — 행동 / 특징 / 보상 (research.md §5)

코드: `kafl/fuzzer/kafl_fuzzer/rl/` (브랜치 `rl-ntstatus`). 이 문서는 코드 기준(커밋 `1b9a80b`)으로 작성.
vocab 크기 V는 파일럿 후 `results/pilot/status_vocab.json`으로 확정 (그 전에는 bootstrap vocab, 스모크 전용).

## 1. 행동 후보 (`rl/actions.py`)

| 행동 | 의미 | 비고 |
|---|---|---|
| `MUTATE(i,k)` | i번째 호출의 최상위 인자 k를 기존 `_mutate_arg` 재귀 변형 | k가 변형 불가(rsc/retval/funcptr/out 스칼라)면 후보 제외 |
| `MUTATE_HANDLE(i,k)` | 인자 k 안의 입력 핸들 슬롯 하나를 {살아있는 다른 핸들 60%, 의사핸들 −1…−6 30%, NULL 10%}로 재바인딩 (살아있는 핸들 없으면 의사핸들 85% / NULL 15%) | **신규**. 원래 fork는 핸들 인자를 변형하지 않음 |
| `INSERT_PRODUCER(i)` | i 앞에 핸들 생성 syscall 삽입 후 i의 핸들 슬롯을 새 핸들에 바인딩 | **신규**. 22621 type.json은 리소스 타입이 전부 Any → 생성자 59개 전체에서 선택 |
| `ADD_CALL(c)` | 맨 뒤에 범주 c∈{create, use, indep} 호출 추가 | 기존 `_add_*_call` 재사용 |
| `INSERT(c)` | 위치 [2, n] (1-based)에 범주 c 호출 삽입 | 기존 `insert()`와 같은 위치 분포 |
| `REMOVE(i)` | i번째 호출 삭제 | **신규**. n ≥ 2일 때만 |

- 핸들 재바인딩은 `Arg.pinned`로 표시, repair는 pinned id가 유효(앞에서 생성, 닫히지 않음)하면 유지. 삽입/삭제 시 위치 기반 id를 이동. default arm은 pinned를 만들지 않음 → JSON·동작 불변 (`tests/test_rl_actions.py::test_default_json_has_no_pinned`).
- 후보 상한 64 (`max_candidates`), 초과 시 균등 샘플링, 상한 전 개수는 에피소드 로그 `n_cands`.
- payload > 한도×0.8: `MUTATE`, `MUTATE_HANDLE`만 허용 (인자 변형 계열; 크기를 키우는 구조 연산 금지).

## 2. 상태 특징 (`rl/features.py`)

### 후보별 수치 (CAND_DIM = 26)
| 열 | 차원 | 상태 유래? |
|---|---|---|
| op one-hot | 6 | |
| 범주 one-hot (ADD_CALL/INSERT) | 3 | |
| 대상 인자 타입 one-hot (scalar, ptr, struct, array, string, resource, funcptr, none) | 8 | |
| HAS_HANDLE (대상 인자/호출에 입력 핸들 슬롯) | 1 | |
| POS (대상 호출 위치 / 길이) | 1 | |
| COV_MA (대상 시스콜에 행동했을 때 신규 local edge 비율 EMA, 0.9) | 1 | |
| HAS_TARGET | 1 | |
| HAS_PROD (대상의 핸들이 앞 호출에 바인딩됨 — 구조 정보) | 1 | |
| CHANGED (대상 호출 상태가 직전 실행 대비 바뀜) | 1 | ✔ |
| PARAM_MATCH (대상 상태가 INVALID_PARAMETER_N이고 N == k) | 1 | ✔ |
| FIRST_FAIL (대상이 프로그램의 첫 실패 NT 호출) | 1 | ✔ |
| PROD_FAILED (대상 핸들의 생산 호출이 실패/미반환) | 1 | ✔ |
| DOWNSTREAM_FAIL (대상이 만든 핸들을 받아 실패한 뒤쪽 호출 수 / 4, 상한 1) | 1 | ✔ |

### 후보별 토큰 (각각 학습 임베딩 8차원)
| 토큰 | 의미 |
|---|---|
| `cand_tok` | 대상 호출의 마지막 상태 |
| `cand_tok_prod` | 대상 핸들을 생산한 (가장 가까운) 호출의 상태 — **실패 전파 대응** |
| `cand_tok_prev` | 대상 바로 앞 호출의 상태 — **국소 순서 정보** |

### 프로그램 전체
| 특징 | 차원 | 상태 유래? |
|---|---|---|
| 길이/32, 살아있는 핸들 수/16, payload 비율, t/T | 4 | |
| 모든 호출 상태 임베딩 평균 풀링 | 8 | ✔ |

"실패"는 NTSTATUS severity 비트(NT_SUCCESS가 아님)로만 판정. 수동 분류(VAL_*)는 정책 입력에 쓰지 않음 (rule 베이스라인, Φ, 로깅에만 사용).

### RQ4 모드
- `nostatus`: ✔ 열 전부 0, 모든 상태 토큰 PAD.
- `nuisance`: 상태 토큰을 균등 무작위 vocab id로, ✔ 열을 Bernoulli(0.1) 잡음으로 대체 (같은 차원·같은 모델 구조 → 용량 대조).

## 3. 정책 (`rl/policy.py`)
SharedScorerPolicy: score = MLP_64-64([cand_num(26), 3×emb(8), glob(4), mean_emb(8)]) → softmax (후보 수 가변).
V(s) = MLP_64-64([glob(4), mean_emb(8)]). 마스킹은 −1e9 (−inf는 entropy gradient NaN 유발 → 수정).

## 4. 에피소드·보상 (`rl/episode.py`)
- 에피소드 = 스케줄러가 꺼낸 시드 1개, T(기본 8) 스텝 × (행동 1개 → 실행 1회). default arm은 원래 stacking 유지.
- 시작 상태의 호출별 상태: 노드 metadata `info.statuses` (corpus에 들어갈 때 저장; 모든 arm 동일).
- terminated = crash/kasan (부트스트랩 없음, Φ(s_T)=0). truncated = T 도달 (V(s_T) 부트스트랩, Φ 유지).
  테스트: `tests/test_rl_episode.py::test_terminated_vs_truncated`, `test_shaping_term_uses_phi_next_on_truncation`.
- r_t = cov_local/Z + α·cov_global/Z + β·(γ·Φ(s') − Φ(s)) + c·1[new unique crash], 기본 Z=10, α=1, β=0.1, c=1.
  - cov_local: 에피소드마다 새로 시작하는 edge 집합 기준 신규 edge 수 (bitmap 비영 인덱스)
  - cov_global: worker 프로세스 단위 누적 edge 집합 기준 (다중 worker에서는 worker별 근사 — 기록)
  - Φ(s) = 반환된 NT 호출 중 수동 분류 VAL_*가 아닌 비율 (NT 호출 없으면 0)
- 행동이 적용 불가(apply 시점 no-op)면 실행 없이 보상 0 스텝으로 기록 (`noop` 카운트).

## 5. 진단 로그
- `$workdir/rl/episodes_<pid>.jsonl`: 행동열, 보상, local/global 신규 edge, 후보 수, 대상 상태 클래스 before/after, 프로그램 길이 시작/끝, 끝 상태 클래스 분포 (보상 해킹 감시용).
- `rl/analyze_episodes.py`: P(op | 대상 상태 클래스), 실패 대상 수리율 — "정책이 호출별 상태를 쓰는가"의 직접 증거.
- `$workdir/rl/train_log.csv` (learner): entropy, approx KL, clip fraction, value/policy loss, explained variance, 에피소드 보상, op 분포, staleness, steps/sec.

## 6. 알려진 한계
- 보상은 프로그램 전체 커버리지 → 잡음. 대응: GAE+value baseline+advantage 정규화, 다중 worker 큰 배치. 보조 과제(대상 호출 다음 상태 예측)는 nostatus 대조와의 공정성 문제로 기본 OFF.
- 평균 풀링은 전역 순서를 버림 → 국소 순서(prev 토큰)·의존성(prod 토큰)으로 일부 보완. GRU/transformer 인코더는 미구현(옵션).
- 기존 repair가 byte/word 필드에 폭을 넘는 값을 쓰는 문제(로드 시 마스킹, 하네스는 캐스팅) — 기존 동작, 수정하지 않음.
