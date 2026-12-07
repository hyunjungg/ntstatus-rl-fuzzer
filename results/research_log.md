# 연구 노트: 계획과 변경 이력

연구 계획과 실험 중 변경 사항을 날짜순으로 기록한다.

## 비교 구조 (2026-11-22 명세 변경)
`MUTATE_HANDLE`, `INSERT_PRODUCER`, `REMOVE`는 default에 없는 행동이다. 따라서
- **RL 효과 주장은 같은 행동 집합을 쓰는 arm끼리만 한다: ppo vs random, ppo vs rule.**
- ppo vs default는 행동 집합 확장 + 정책이 섞인 **"시스템 전체 개선"**으로 따로 보고하며, RL 효과의 근거로 쓰지 않는다.

## Arm (명세 §7.1 교체, 2026-11-22)
| arm | 설명 | 평가 |
|---|---|---|
| default | 기본 퍼저 (50/30/20, stacking) | 본 평가 |
| random | 후보 집합 균등 랜덤 | 본 평가 + held-out |
| rule | NTSTATUS 규칙 (VAL_HANDLE→MUTATE_HANDLE/INSERT_PRODUCER, _N→MUTATE(i,N), VAL_LENGTH→스칼라 MUTATE, 그 외 default 가중치) | 본 평가 |
| ppo | 본 정책 (학습 후 고정) | 본 평가 + held-out |
| ppo_g0 | γ=0 PPO (순차성 제거) | 본 평가 |
| ppo_nostatus | 상태 특징 제거 후 재학습 | 본 평가 |

- 본 평가: 6 arm × **5시드 × 3h**, train 계열 풀. held-out 평가: ppo, random × **3시드 × 3h**, held-out 계열 풀.
- 삭제: bandit (ppo_g0가 "순차성이 필요한가"에 답함 — 정책경사로 학습한 contextual bandit에 해당), ppo_nuisance, α ablation.
  주 보상 설정은 α=1 고정. β=0 ablation은 시간이 남을 때만 (하면 결과 그대로 보고).
- 따라서 RQ4의 "모델 용량" 대조(nuisance)는 하지 않는다 → 한계에 명시.

## 연구 질문과 가설
| RQ | 가설 (방향) | 비교 | "지지" 판정 |
|---|---|---|---|
| RQ0 신호 존재 | VAL_* 비율 ≥ 20% (K1), 행동 연결 가능 코드 합 ≥ 실패의 10% (K2) | 파일럿 | 두 기준 모두 충족 |
| RQ1 RL 효과 | ppo > random, ppo > rule (전역 edge AUC, 같은 wall-clock) | 같은 행동 집합 | 차이의 bootstrap 95% CI 하한 > 0 |
| RQ1' 시스템 개선 | ppo > default | 행동 집합 다름 (별도 보고) | CI 하한 > 0 |
| RQ2 순차성 | ppo(γ=0.99) > ppo_g0 | | CI 하한 > 0, 0 포함 시 "순차성 이득 없음" |
| RQ3 일반화 | held-out 계열에서 고정 ppo > random | held-out 풀, 3시드 | CI 하한 > 0 (3시드라 검정력 낮음 명시) |
| RQ4 상태 기여 | ppo > ppo_nostatus | | CI 하한 > 0 |
| (보조) 상태 사용 증거 | P(MUTATE_HANDLE | 대상 VAL_HANDLE) > P(MUTATE_HANDLE | 그 외), 실패 대상 수리율 ppo > random | `rl/analyze_episodes.py` | 기술 통계로 보고 (인과 주장 아님) |

부정적 결과(가설 반대 또는 CI가 0 포함)도 동일한 형식으로 보고한다.

## 고정 사항
- 주 지표: 전역 PT edge 수 vs wall-clock 곡선의 AUC (0~3h), 보조: 최종 edge, 유효 호출 비율, 고유 크래시(BugCheck), execs/sec
- 통계: 시드 간 bootstrap 95% CI (10,000회), arm 간 차이 CI, IQM 병기
- 시드 수 / run 시간: **5시드 × 3h** (held-out 3시드 × 3h) — 계산 예산 사유
- 공정성: 같은 빌드, 같은 type.json·풀, 같은 kickstart 시드, 같은 VM 수(동시 3), 같은 코어 종류 pinning(P코어 0/2/4), NTSTATUS 수집·로깅은 모든 arm에서 ON, VM 메모리 4096 MB
- **보상/종료**: crash bonus와 에피소드 terminated는 BugCheck(`crash`)만. 하네스 `kasan`(유저모드 예외 VEH, 할당기 canary 파손)은 로그만 남기고 보상·종료에서 제외 — 모든 RL arm 동일
- 중단 기준 K1/K2: 위 표 RQ0 기준

## 확정 사항 (2026-11-23)
- 타깃: Win11 22H2 22621.382 / `22h2.22621.382_Types_26_Apr.json`. 리소스 타입 전부 Any.
- **train/test 계열 분할** (이름 접두사 기준, `results/pools/{train,test}_pool.json`, families.json):
  - **test(held-out) = Registry + Transaction + Memory_Section = 104 syscall (22.1%)**. 각 계열 자체 생성자 보유.
  - train = 나머지 366 (Process_Thread, File, Sync, ALPC_Port, Token_Security, Object_Directory, Other).
  - 한계: 리소스 타입이 전부 Any → 핸들이 계열 경계를 넘음(예: NtClose가 train·test 핸들 모두 수용). 타입 기준 완전 격리는 불가, 이름 기준이 최선. 보고서에 명시.
  - vocab_train = 파일럿 로그에서 **train 계열 NT 호출만** 걸러 재생성 (`status_vocab_train.json`, 26 코드). held-out 평가는 이 vocab 사용(누수 방지). 파일럿이 전 계열로 돌았다는 점은 한계로 기록.
- **rule 정의 고정**: `kafl_fuzzer/rl/strategies.py::RuleNtstatus`, 커밋 **07cb0bf**. 우선순위 티어 R1(VAL_HANDLE→MUTATE_HANDLE/INSERT_PRODUCER, _N→MUTATE(i,N)) > R2(VAL_POINTER→ptr MUTATE, VAL_LENGTH→length-arg MUTATE) > R3(VAL_LENGTH 기타 scalar, VAL_INFOCLASS→scalar) > R4(OTHER→MUTATE). rule_p=0.9.
- T=8, γ=0.99, **β=0.25, λ=1e-3**, c=1, Z=10. **보상 = log1p(cov_global)/Z + λ·mean_over_calls(Σ_e 1/√N(e)) + β·(γΦ(s')−Φ(s)) + c·1[new crash], 학습 시 running std 스케일링(clip 없음).** N(e)=전역·전 worker 누적 hit 수(실행당 1회). ppo_g0는 γ=0이므로 shaping항이 −βΦ(s)가 됨(γ=0 MDP에서도 potential-based). cov_local은 보상에서 제거(로그만), α ablation 없음. **학습 종료 조건 = total_steps(모든 PPO 변형 동일), wall-clock 아님** (공정성; nostatus가 더 빨라 스텝 수가 달라지는 것 방지).

## 변경 이력
- 2026-11-22 연구 계획 작성
- 2026-11-22 타깃 확정(22621 + Any json), run 시간 3h 확정
- 2026-11-22 명세 변경: 비교 구조 명시, arm 축소(bandit/ppo_nuisance/α ablation 삭제, ppo_nostatus 유지), held-out은 ppo·random 3시드, kasan을 보상·종료에서 제외
- 2026-11-23 **보상 변경 (평가 전, C2 스모크 근거)**:
  1. 에피소드 baseline 실행 도입: cov_local이 시드 자체 커버리지를 첫 스텝에 "신규"로 집계(첫 스텝 평균 ~2,300 edge) → 변형 없는 시드 1회 실행으로 기준선(오버헤드는 baseline_execs로 기록).
  2. 학습 보상 running std 스케일링(clip 없음).
  3. 커버리지 보상 log1p 압축: raw edge 수(0~4,500 스파이크)를 value가 예측 불가(explained_var≈0). 평가 지표(전역 PT edge 수)는 영향 없음.
  4. critic 안정화: actor/critic 공유 임베딩을 critic 입력에서 detach + PPO value clipping(vclip=0.5) + 호출별 syscall 임베딩 추가.
  5. **cov_local 제거 (길이 해킹)**: 스모크4(ppo, 21 업데이트)에서 정책이 호출 추가로 수렴 —
     행동 분포 MUTATE 52%→5%, MUTATE_HANDLE 11%→0%, ADD_CALL 12%→52%, INSERT 8%→41%;
     프로그램 길이(에피소드 끝) 6.6→11.1; 에피소드 cov_local 합 455→1,201 증가하는 동안
     **cov_global 합 38.5→0.2로 붕괴**. 에피소드 로컬 신규 edge가 프로그램 길이에 비례해 보상을 줌.
     → 보상을 cov_global(전역 bitmap 기준 신규 edge) 중심으로 변경. 명세 §5.5의 cov_local/α ablation은 수행하지 않음(근거 위).
- 2026-11-23 **희귀도 보너스 도입 + λ·β 고정 (평가 전)**: 스모크5(cov_global만)에서 정상상태 cov_global>0 스텝 0.39%, 보상 크기의 89%가 shaping → 커버리지 신호 희소.
  희귀도 보너스 추가 후 스모크6(36 업데이트): 길이 3.5→3.7(중간 6.3 후 복귀), ADD+INSERT 마지막 14%(중간 최고 54%), REMOVE 10%, INSERT_PRODUCER 3%, cov_global/ep 25.4→3.5.
  후반 절반 mean|cov+rare|=0.0098, mean|shape|=0.0042(비 2.33) → β 0.1→0.25, λ=1e-3로 고정. explained_var는 마지막 10회 평균 ~0.03.
  한계: 학습은 3 worker가 N을 공유해 희귀도 항이 더 빨리 감소 → 실제 비율은 C3에서 항목별 로그로 보고.
- 2026-11-23 학습 스크립트 수정: learner를 kAFL purge 이후에 시작(이전엔 policy 파일이 지워질 수 있었음), worker를 P코어 0/2/4에 pin(taskset), learner는 코어 6–11.
- 2026-11-23 03:13~04:21 **보상·행동공간 재수정 (평가 전)**:
  v1 학습(β=0.25, λ=1e-3 mean_over_calls)이 ppo 66%에서 단일 호출 프로그램으로 붕괴(REMOVE 27%, 핸들 행동 0%) → 중단.
  스모크7~10: phi count → 길이 해킹, rarity top4 → 길이 해킹, 길이 밴드 → REMOVE/INSERT churn + entropy 붕괴.
  **최종 고정**: rarity = λ·(이번 실행 edge 중 1/√N 상위 4개 합), λ=0.02; Φ=유효 호출 비율(원래 정의), β=0.05; ent_coef=0.05;
  **행동 후보 제약(모든 RL arm 동일)**: 길이 ≥8이면 INSERT_PRODUCER/ADD_CALL/INSERT 제외, 길이 ≤2면 REMOVE 제외. 코드 a580a80.
  스모크10: 길이 6.2→7.8(상한 근처 안정), entropy 3.3→3.06 유지, MUTATE 38%, MUTATE_HANDLE 8%, REMOVE 24%(기준 20% 소폭 초과), INSERT_PRODUCER 0%(길이 상한에서 구조적 제외 영향), cov_global/ep 20.7→3.1(붕괴 없음), |cov+rare| ≈ 5×|shape|.
  기준 일부 미충족이나 시도 중 가장 건강하여 진행.
- 2026-11-23 12:35 **NtFilterToken 제외**: NtFilterToken은 호출 1회 ≈333 ms(속도 분석 results/eval/speed_analysis.md), canary KASAN 오탐 최다 원인. type json에서 이 시스콜만 제거(`22h2.22621.382_Types_26_Apr_noFilterToken.json`, NtFilterTokenEx는 유지), train 풀 366→365.
  모든 arm 동일 적용. v2 정책·평가(시드1 6arm+시드2 일부)는 NtFilterToken 포함 조건이므로 폐기, 같은 설정으로 재학습(v3) 후 평가 처음부터 재시작.
- 2026-11-23 12:50 **본 평가 시드 5→3 (시간 제약)**: 본 평가 6 arm × 3시드 × 3h, held-out ppo/random × 3시드 유지. 평가 시작 전 결정(v3 결과 미관측). bootstrap CI는 3시드 기반 → 검정력 낮음을 보고서에 명시.
- 2026-11-23 20:3x **v4 (v3 평가 시드1 완료·시드2 일부 후 중단)**:
  1. NtSetContextThread 제외 (`22h2.22621.382_Types_26_Apr_v4.json` = noFilterToken − NtSetContextThread, train 풀 364). 근거: v3 crash 20개 중 19개가 이 시스콜 포함(하네스 스레드 컨텍스트 파괴 의심), v3 ppo 학습 중 crash 123개/terminated 232 ep(g0·nostatus는 1) → crash 보너스 보상 해킹.
  2. crash 보너스 c=0 (BugCheck를 온라인으로 검증할 수 없음). crash는 여전히 종료 조건·로그로 기록, 사후 검증.
  3. 학습 total_steps 300k → 1M (v3 정책 entropy가 무작위 수준).
  4. 학습 시드: 변형당 3개(1,2,3). **평가 시드 s는 학습 시드 s 정책 사용** → CI에 학습 분산 포함.
  나머지(보상 λ=0.02 top4, β=0.05, ent_coef 0.05, 길이 밴드 2~8, 평가 6 arm × 3시드 × 3h + held-out) 동일. v3 결과는 `results/*/v3`, `runs/*_v3`에 보존, 결론에 사용 안 함.
- 2026-11-24 **v5 (평가 전)** — v4 학습 시드1 분석 후 중단:
  1. shaping을 "행동이 겨냥한 호출의 상태 변화"로 변경(shaping_mode=target): β·(ok(대상 after)−ok(대상 before)), ADD/INSERT/REMOVE는 0. 근거: v4 ppo 후반 REMOVE가 Φ(전체 유효비율) shaping으로 최고 보상(+3.7e-3), INSERT_PRODUCER −7.2e-3 → 핸들 행동 소멸.
  2. type json v5: 포인터인데 scalar로 된 인자 302개 수정(0223_llm_type_fix.json 기준, MS 프로토타입 표본 대조), 생성자 23종 arg1(PHANDLE)을 resource-out으로 수정. 목록 results/type_fixes_v5.txt.
  3. 생성자 템플릿 32종(VM에서 생성자·NtClose 모두 STATUS_SUCCESS 확인, held-out 계열 제외) — INSERT_PRODUCER가 확률 0.8로 사용. 소비자 이름 키워드 기반 객체 종류 매칭(확률 0.9). results/producer_templates.md.
  4. 생성자 시드 93개(--seed-dir, 모든 arm 동일 — default 포함).
  5. ReturnLength 힌트: 하네스가 마지막 ptr→scalar 출력 인자 값을 보고, VAL_LENGTH 호출의 길이 인자 MUTATE 시 그 크기로 설정+버퍼 확장(39개 시스콜).
  나머지(보상 λ=0.02 top4, β=0.05, ent 0.05, 길이 밴드, c_crash=0, 1M 스텝 × 3변형 × 학습시드 3, 평가 6 arm × 3시드 × 3h + held-out) v4와 동일. 3·4·5는 모든 RL arm(random/rule/ppo*) 공통 → RL 효과는 여전히 ppo vs random/rule로만 주장.
  스모크(30분): 핸들 실패 소비자 수리율 v3 random 0.0%/ppo 0.2% → v5 random 5.2%/ppo 18.2%; 생성자 성공률 3.5%→20~35%.
- 2026-11-24 02:0x **v5 shaping 재수정 (학습 중단 후 재시작)**: shaping_mode=target에서 break-then-fix 해킹 발견(ppo_s1 50%: INSERT_PRODUCER 평균 shaping +10.9e-3, REMOVE 26%, entropy 2.55→1.82 — REMOVE/생성자 MUTATE로 소비자를 깨뜨려도 벌이 없고 재삽입은 보상). → shaping_mode=aligned: β·Δ(#ok) over 행동 전후 모두 존재하는 호출(삽입·삭제된 호출 자체는 제외). 깨뜨림·수리가 대칭(테스트로 확인). 커밋 edaf0e0. 기록 runs/train_v5a_hack.
- 2026-11-24 02:4x **REMOVE 최소 길이 2→4 (학습 재시작)**: aligned shaping 학습 ppo_s1 45%에서 길이 6.3→3.5, REMOVE 28%, INSERT_PRODUCER 0% — 모든 보상 버전에서 반복된 "짧은 프로그램" 수렴. 행동 후보 제약을 len≤4에서 REMOVE 금지로 강화(모든 RL arm 동일). 기록 runs/train_v5b_shrink.
- 2026-11-24 07:0x **인프라: kAFL 주기적 QEMU 재시작 비활성화** (examples kafl.yaml restart_threshold 240000→1e8, 모든 arm·이후 학습/평가 동일): v5 학습에서 재시작(240k execs마다, 스냅샷 load) 직후 QEMU SIGABRT 반복(ppo_s1 재시작7/abort5, ppo_nostatus_s1 11/10)으로 worker 소실. v3 평가는 재시작 시 abort 0 → v5(새 하네스·시드) 조합에서만 발생. 정책·보상 무관. ppo_s1·ppo_g0_s1·ppo_nostatus_s1 학습은 재시작 설정 하에서 완료(일부 worker 손실, 스텝 기준이라 학습량 동일).
- 2026-11-24 16:5x **인프라: QEMU-Nyx SUBMIT_PANIC 하이퍼콜 abort 제거**(nyx/hypercall/hypercall.c submit_panic·submit_kasan, 예상 밖 메모리 모드에서 abort→무시; kasan 분기는 19:20 추가). 시드1 첫 3개 평가 run 이후 모든 run 적용.
- 2026-11-24 19:3x **v6 (v5 평가 중단 후 즉시 v6)**. v5 평가는 시드1 일부(default·rule 완료, random 재실행·ppo·nostatus 진행 중)에서 중단, 보존(runs/eval_v5_partial, results/*/v5).
  근거: 천장 측정(runs/ceiling) — 모든 호출 SUCCESS + 소비자가 생성자 핸들 사용인 프로그램 157개만으로 14.0k edge, 여기서 default 변이 시 9.5분에 35.9k(v5 평가 전 arm 3시간 25~30k) → 유효 생성자→소비자 체인 도달이 병목.
  변경: (1) 보상에 **새 유효 체인 보너스** κ=0.05/쌍 — 생성자·소비자 모두 성공하고 소비자가 그 생성자 핸들을 쓴 (생성자명, 소비자명) 쌍이 전 worker 통틀어 처음일 때(crc32 공유 테이블, 시드에 이미 있던 체인 제외). (2) **수리 shaping 희귀도 게이트**: 그 실행의 최대 1/√N < 0.1(모든 edge가 100회 넘게 맞음)이면 양의 수리 보상 0(깨뜨림 감점은 유지). (3) 시드: v5 생성자 시드 93 + 유효 체인 프로그램 157 = 250개, 모든 arm(default 포함) 동일. QEMU hypercall abort 패치 포함. 나머지 v5와 동일. 커밋 08fc219.
- 2026-11-24 19:4x **v6 범위 축소**: ppo_g0(RQ2 순차성) 제외 — 학습·평가 모두. RQ2는 v5 학습에서의 행동 차이(ppo 삭제-재삽입 vs g0 MUTATE 위주)를 기술적 관찰로만 보고. 학습 2변형 × 시드 3, 본 평가 5 arm(default, random, rule, ppo, ppo_nostatus) × 3시드, held-out ppo/random × 3시드 유지.
- 2026-11-24 19:5x **보조 지표 추가 (v6 평가 시작 전, 결과 미관측)** — 연구 의도(유효 생성자→소비자 체인)를 직접 재는 지표. 주 지표(AUC)와 판정 기준은 그대로.
  S1 **유효 체인 수**: 3h 최종 corpus 전체에서, 소비자가 생성자 핸들(retval 참조)을 쓰고 생성자·소비자 모두 NT 성공(severity 0)인 서로 다른 (생성자명, 소비자명) 쌍의 수. (`scripts/chain_metrics.py`, corpus+metadata statuses 기반 — 모든 arm 동일 측정)
  S2 **유효 체인 입력 비율**: 최종 corpus 중 유효 체인 ≥1개를 가진 입력의 비율.
  S3 **핸들 실패 수리율**(RL arm만, episodes 로그): 대상이 VAL_HANDLE이던 행동 후 대상이 실패가 아닌 비율.
  통계: S1·S2는 주 지표와 같은 bootstrap 95% CI로 arm 간 차이 보고(ppo vs random/rule/nostatus). S3은 기술 통계.
- 2026-11-24 20:5x **v6b 보상 수정 (평가 전, 학습 ppo_s1 38%에서 중단·재시작)**: v6 학습 로그 분석 — (1) 체인 보너스가 (생성자,소비자) 이름 쌍 첫 발견에만 주어져 초반 INSERT_PRODUCER가 4.3% 확률로 받다가 쌍이 소진되며 후반 전 행동 0% → 포화. (2) 희귀도 게이트를 양의 수리 보상에만 적용해 깨뜨림 감점만 남는 비대칭 → 상태를 바꾸는 행동(INSERT_PRODUCER shaping −2.8e-3)이 불리해져 0%로 소멸.
  수정: 체인 보상 = κ·(Φc(s')−Φc(s)), Φc = Σ_{프로그램 내 유효 체인 쌍} 1/√N(쌍), N은 그 쌍이 새로 형성된 누적 횟수(전 worker 공유). 형성 +w, 파괴 −w(대칭, 순환 합 0), 드문 쌍일수록 큼, 감소하되 0이 되지 않음. κ 0.05→0.1. 희귀도 게이트를 대칭으로(희귀 edge 없으면 수리 shaping 자체 0). 커밋 v6b. 기록 runs/train_v6a.
- 2026-11-24 21:1x **인프라: worker 복구** — v6b ppo_s1 학습에서 QEMU가 libxdc PT 디코더(capstone X86 disassembler reader) SIGSEGV로 죽고 worker가 SHM 재시도 3회 후 종료. worker.py: 노드 실행 실패 시 노드를 crashing 처리 후 QEMU 완전 재시작하고 계속(실패 시에만 종료). 커밋 80f7673. 다음 학습 변형부터 적용(현재 ppo_s1은 2 worker로 스텝 기준 계속).
- 2026-11-24 22:4x v6b ppo_s1 학습 재시작: 구 worker 코드로 시작된 run에서 3 worker 모두 QEMU 크래시로 소실, 29분 정지(73%). worker 복구 수정(80f7673) 적용 상태로 학습 처음부터 재시작. 기록 runs/train_v6b_stall.
- 2026-11-24 22:4x **인프라: QEMU SET_AGENT_CONFIG 중복 호출 abort 제거** (nyx/hypercall/configuration.c). v6b 학습 정지 원인 백트레이스: libxdc PT 디코더 SIGSEGV 1회 + `handle_hypercall_kafl_set_agent_config` "called twice" nyx_abort 반복 — 퍼징 중 하네스 init 핸드셰이크가 다시 실행됨(복제된 하네스 프로세스 추정). submit_panic/submit_kasan 패치와 같은 원칙으로 무시. 재빌드 22:41, worker 복구(재시작 시 새 바이너리 사용)와 함께 적용.
- 2026-11-25 00:1x 인프라: 공유 RL memmap(edge_hits, chains) 생성 경쟁 수정(원자적 생성, 커밋 6f1bd3b) — ppo_nostatus_s1에서 worker 1개가 시작 시 "mmap length > file size"로 사망. ppo_nostatus_s1만 3 worker로 재시작(ppo_s1은 완료본 유지, train_all에 완료 변형 건너뛰기 추가).
- 2026-11-25 04:1x 인프라: set_agent_config의 나머지 sanity abort(input_buffer_size≠0, 설정 읽기 실패, magic/version 불일치)도 무시로 변경(재진입 하네스 init). ppo_s3 학습에서 configuration.c:99 abort 7회, worker 복구로 1회 회복 확인. 재빌드 04:10.
- 2026-11-25 10:4x 인프라: Nyx 블록 COW 캐시(secondary 3GB) 가득 참 시 abort → 쓰기 무시+플래그로 변경(nyx/snapshot/block/block_cow.c 2곳). 평가 ppo_nostatus seed1이 1h(3626s)에 이 abort로 조기 종료 → eval_all 규칙대로 1회 재실행(새 3h, 이전 기록 seed1.early* 보존). 재빌드 10:41, 이후 시작 run 적용. 원인 추정: 유효 파일 핸들(NtCreateFile 템플릿) 공급으로 대량 디스크 쓰기가 실제로 성공.
- 2026-11-25 12:0x **v7 (v6 평가 중단 후 즉시 v7)**. v6 평가는 시드1(default/random/rule 완료, ppo·nostatus·default2 진행 중)에서 중단·보존(runs/eval_v6_partial, results/*/v6).
  근거: v6 시드1 — 실행 횟수 기준으로 ppo ≥ random(200k/400k/500k execs: 26.6/27.4/27.5k vs 25.3/26.7/26.8k)이나 처리량 86 vs 145 exec/s로 wall-clock 열세. 실행당 평균 12.1ms vs 6.65ms, 정책 계산은 ~0.3ms → 원인은 ppo가 만드는 무거운 프로그램(유효 체인·생성자 다수)의 게스트 실행 시간. 보상에 시간 비용 없음.
  변경: **시간 인식 보상** — 스텝 보상(커버리지+희귀도+shaping+체인, crash 제외) × time_ref/max(실행시간, floor), time_ref=3ms, floor=1.5ms(실행시간 = 호스트 측 send_payload 벽시계). 정책이 "실행당"이 아니라 "초당" 이득을 최적화 → 주 지표(wall-clock AUC)와 정렬. 나머지 v6b와 동일. 커밋 v7.
  **보조 지표 S4 추가(v7 결과 관측 전)**: 실행 횟수 기준 AUC — 전역 edge vs 누적 실행 수 곡선을 0~N_min(그 시드의 arm 중 최소 총 실행 수)까지 적분해 평균. 처리량과 무관한 정책 효율. 참고: v6 시드1에서 이 지표의 부분 경향은 이미 확인함.
- 2026-11-25 13:0x 인프라: **디스크 가득 참(0B)으로 v7 ppo_s1 학습 정지**(37%). 원인: learner가 소비한 rollout을 rollouts/consumed에 보관(학습 run당 ~6GB) + 보관 run 스냅샷. 조치: 보관 run의 스냅샷·page_cache·rollout 삭제(가용 280GB), learner가 소비 rollout을 삭제하도록 변경(커밋 60339fa, 966f9e0). v7 학습 처음부터 재시작. 기록 runs/train_v7_diskfull.
- 2026-11-26 01:5x 버그 수정: ReturnLength 힌트가 원소 템플릿 없는 이종 배열을 키울 때 None을 넣어 _repair_arg에서 AttributeError → rule seed2 평가가 2.1h에 worker 사망(eval_all 규칙대로 재실행). 수정: 빈 이종 배열이면 힌트 미적용, _repair_arg가 None 허용(커밋 d286fa2). 모든 RL arm 공통 코드 경로. 이후 시작 run 적용(rule seed2 재실행은 수정 전 코드로 시작).
- 2026-11-26 03:5x rule seed2 재실행도 수정 전 코드로 시작돼 같은 힌트 버그로 1.94h 사망 → 두 시도 모두 무효(seed2.early*, seed2.crash2 보존). 평가 큐 종료 후 수정 코드로 rule seed2 단독 재실행(scripts/rerun_after_eval.sh). 수정 전 코드로 끝까지 완료된 run(ppo seed2 등)은 버그 경로를 만났어도 크래시 없이 완료 → 유효로 간주.
- 2026-11-26 08:5x held-out 평가 실패 수정: held-out은 test 풀을 쓰는데 시드(seeds_v6)가 train 풀 시스콜이라 로드 시 KeyError로 1분 내 종료(6 run 전부). held-out은 ppo·random 모두 **시드 없이**(kickstart만) 재실행 — 두 arm 동일 조건이므로 RQ3 비교는 공정. 본 평가와 held-out의 절대값은 시드 차이로 직접 비교 불가(명시). scripts/rerun_heldout.sh, run_kafl.sh NO_SEEDS.

## 2026-11-26 추가 실험: ppo_bc = rule 모방(BC+DAgger) → PPO 미세조정
- 동기: 본 평가 사후 분석(research_notes "왜 rule이 이겼나") — rule은 처리량·초반 선점, ppo는 step당 효율·체인 다양성 우위. 둘을 결합.
- 1) BC 데이터: rule(eval_rule 설정, rule_p=1.0, REMOVE 미제공 remove_min_len=99)로 train 풀 퍼징 30분×VM1, (특징, rule 선택, rule 최상위 tier 후보 집합) 기록. 손실 = −log Σ_{j∈tier} π(j) (rule이 tier 내 균등 선택 → 다봉 라벨).
- 2) DAgger 1~2 라운드(Ross et al. 2011): BC 정책이 행동(β=0)하며 방문한 상태에 rule 라벨 → 데이터 합쳐 재학습. 분포 이동(오류 누적) 완화.
- 3) PPO 미세조정: BC 정책 초기화, v7 보상 그대로, REMOVE 미제공, KL(π_BC‖π) 계수 0.1→0 (50만 step 선형 감쇠: rule은 출발점, 나머지 NTSTATUS 대응은 PPO가 학습), critic warm-up 5 업데이트, 1M step, 시드 1–3.
- 4) 평가: ppo_bc 3시드×3h(eval_ppo_bc, REMOVE 미제공), 기존 rule/random/ppo 결과와 비교(동일 하네스·시드·풀). 주 결과(RQ1 음성)는 변경 없음 — 이 실험은 exploratory 결과로 별도 보고.
- 기록할 진단: BC 일치율(rule 정답 집합 포함률, op별), DAgger 전후 일치율, 학습 중 kl_ref·REMOVE 0%·op 분포.
- 11-26 16:2x 인프라: bc_collect 첫 시도 VM 기동 실패("ToPA allocation failure" — 호스트 메모리 단편화). compact_mem.sh 후 재시작. run_kafl.sh 단독 실행 시에도 compact 필요(eval_all은 내부에서 수행).
- 11-26 19:4x ppo_bc 수정(학습 중 발견, 평가 전): 시드1(v0)에서 KL이 0이 된 50만 step 이후 **BC 지식 망각** — 보상 0.030→0.015로 반감, entropy 1.6→2.9(ent_coef 0.05가 거의 균등 분포로 밀어냄), INSERT_PRODUCER 13%→0%(핸들 행동 소멸). 미세조정 중 사전학습 망각(catastrophic forgetting)의 전형. 수정: KL 계수 0.1→**하한 0.03**(0으로 안 내림), ent_coef 0.05→**0.01**(BC 초기화 정책은 이미 분포가 넓어 큰 entropy 보너스 불필요). 시드1 재학습, v0는 runs/train/ppo_bc_s1_v0·results/train/*_v0에 보존(평가 안 함).

## 2026-11-27 추가 arm: ppo_res (residual rule prior + PPO)
- π(a|s) ∝ π_rule(a|s)·exp(f_θ(s,a)); π_rule = rule 최상위 tier 균등(없으면 기본 op 가중) ⊕ ε=0.1 균등 혼합. f_θ 마지막 층 0 초기화 → 시작 정책 = rule. 근거: Silver et al. 2018, Johannink et al. 2019 (residual RL). ppo_bc 음성(다양성 붕괴) 후 rule의 tier 내 균등성을 구조적으로 보존하려는 목적.
- 그 외 v7 그대로(보상, remove_min_len 4, max_len 8), ent_coef 0.01, 1M step × 시드 1–3, 평가 3시드×3h(eval_ppo_res). 스모크(1.6만 step): 초기 op 분포 MUTATE .68/MH .17/IP .07 = rule 평가 분포와 일치.
- 11-27 12:3x ppo_res 수정(학습 중, 평가 전): v0 시드1 30만 step에서 REMOVE 1%→26%, MUTATE_HANDLE 17%→0%(핸들 행동 소멸), ADD/INSERT 증가 — residual 보정이 rule 사전분포를 자유롭게 덮어써 v7 ppo와 같은 추가/삭제 반복으로 수렴. 수정: KL(π‖π_rule) 계수 0.05 추가(사전분포가 낮게 보는 행동—REMOVE 등—으로 몰리는 것을 억제, rule이 의견 없는 상태에서는 사전분포가 넓어 제약 약함). v0 보존(runs/train/ppo_res_s1_v0).

## 2026-11-27 추가 arm: ppo_res_st (ppo_res + NTSTATUS 진전 보상)
- 동기(사후 분석, breadth_depth.py): rule 신규 edge의 72–80%가 "깊이"(이미 본 syscall 안 새 분기) vs ppo_res 67–70%, random 67–75%. rule은 실패 호출의 지목된 인자를 반복 수리해 검증 단계를 통과 → 깊은 분기. v7 보상은 즉시 신규 edge만 보상해 이 진전을 못 봄.
- 추가 항: r_st = κ_st·ΔΦ_st, Φ_st = Σ_{프로그램 내 호출} 1/√N(syscall, 원시 NTSTATUS), 새로 나타난 쌍만 N+=1(체인 포텐셜과 동일 형식 → break-then-fix 순환 합 ≈ 0). κ_st=0.1. 나머지 ppo_res와 동일(residual prior, KL_prior 0.05, ent 0.01). 시간 스케일 적용 대상에 포함.
- 1M step × 시드 1–3, 평가 3시드×3h(eval_ppo_res_st). 비교: ppo_res(효과 분리), rule, random.
- 스모크(1.6만 step): r_st 평균 0.0073(신규 edge 항 0.014의 절반), 36% step에서 비0, 범위 [−0.33, +0.16] — 지배하지 않는 조밀한 신호. op 분포 정상(REMOVE 1%).

## 2026-11-28 장시간 평가 (12h)
- 질문: ppo_res의 체인 다양성 우위(3h S1 +60 vs rule)가 장시간에서 커버리지로 전환되는가? 3h 결과(rule 커버리지 우위)가 12h에서도 유지되는가?
- 설계: rule, random, ppo_res × 시드 1–3 × 12h, 라운드=시드(3 arm 동시, cpu 0/2/4), 동일 시드·풀·하네스·정책(3h 평가와 같은 ppo_res_s{S}_policy.pt). 조기 종료 시 1회 재시도.
- 주 지표: 12h edge AUC(정규화), 보조: 최종 edge, S1, S2, 깊이 비율, 3h 대비 순위 변화. 판정: bootstrap 95% CI(3시드).

## 2026-11-29 알고리즘 비교: A2C, DQN vs PPO (v7 설정 그대로)
- 동일: v7 보상·행동공간(remove_min_len 4, max_len 8)·특징·정책망(SharedScorer, 1.9만 파라미터)·1M step·3 workers·시드 1–3·평가 3h×3시드(본 평가와 동일 조건) → 기존 ppo/random/rule 결과와 비교.
- A2C: 같은 learner에서 ratio clipping·value clipping 제거, 배치당 1 epoch 전체 배치(GAE λ=0.95 유지).
- DQN: scorer 출력 = Q(s,a), double DQN + Huber + target hard sync 500 grad step, replay 10만, 배치 256, replay ratio 1, lr 1e-4, ε 1.0→0.05 (worker당 10만 선택), 평가 ε=0.05. 에피소드 끝(T=8)은 terminal 처리(단순화, 명시).
- 오프라인 테스트: 가짜 롤아웃으로 두 learner 1회 업데이트 정상.

## 2026-11-29 커버리지 원인 분석
- 12h seed2 코퍼스(rule 44.7k vs ppo_res 34.5k vs random 33.2k)를 kafl cov로 PT 재생 → edges_uniq.lst → Ghidra(ntoskrnl 22621.382, VM 이미지에서 추출, base fffff8050f800000)로 함수/블록 매핑 → rule만 덮은 Nt* syscall·내부 함수 식별.
- 추가: **SAC-Discrete**(twin Q + Polyak τ=0.005, α 자동조정, 목표 엔트로피 0.5·log|후보|, replay 10만, 배치 256) — 학습 1M×3시드. **LinUCB**(기존 구현, α=0.5, λ=1, 즉시 보상만, 사전학습 없이 평가 3h 동안 온라인 학습). 평가: a2c/dqn/sac/bandit × 3시드×3h, 슬롯 3개(cpu 0/2/4) 순차.
- 11-29 14:4x 인프라: kafl cov 첫 시도 즉시 종료(-ip0 미지정 시 종료) → -ip0 넓은 범위 + --log-hprintf로 각 worker 부팅의 실제 ntoskrnl 베이스 기록(KASLR로 부팅마다 다름). 1MB 초과 payload 2–3개(SHM 한도)로 worker 사망 → ≤1020KB 입력만 하드링크한 사본으로 재생. a2c s1 학습은 VM 확보 위해 중단 후 재시작(결과 무관).
- 11-29 15:04 OOM: 분석 스크립트(cov_map.py)가 100MB+ 압축 PT 트레이스를 통째로 메모리에 풀어 17.9GB 사용 → OOM killer, tmux 세션과 함께 백그라운드 작업(cov 재생, 학습 파이프라인) 종료. 수정: 트레이스를 스트리밍으로 읽도록 변경. cov 재생·파이프라인 처음부터 재시작.
- 11-29 15:2x 메모리: kafl cov의 QEMU가 PT 추적 버퍼로 각 7.5–8.5GB(게스트 4GB) → 3대 합 ~24GB, 가용 3.9GB. ppo_res·random 재생은 worker 2개(-p 2)로 줄임. 분석 스크립트는 VM이 돌 때 실행하지 않음.
- 11-29 16:2x cov: rule 재생 worker 1개 QEMU가 종료 신호 후 정지(16:00~16:26) → 해당 QEMU kill로 해제. rule 4478 중 2992 trace(나머지는 ptdump 디코드 실패·미기록). 각 arm의 trace 비율을 함께 보고.
- 11-29 18:2x cov: kafl cov 자체 리포트 집계(Parsing traces)가 40분+ 소요 → 불필요(자체 cov_map.py 사용)하여 종료, trace 파일 보존.
- 11-29 21:5x 관찰: dqn s1 35.7만 step에서 greedy 정책이 INSERT_PRODUCER 49% + REMOVE 31%로 쏠림 — v7 ppo 초기 버전들이 보였던 '추가·삭제 반복' 평형점(사례 2/4/10)과 같은 방향. q_mean 0.33·qloss 0.06으로 발산은 없음. 결과는 평가에서 그대로 보고.
- 11-29 23:2x 관찰: sac s1 종료 시 정책 entropy 3.63(후보 ~36개 균등≈3.6) — α 1.0→0.31로 감소했지만 actor가 거의 균등 분포에 머묾(Q 차이가 작아 soft-max가 평평). 사실상 random에 가까운 정책; 평가에서 그대로 보고.
- 11-30 04:5x 인프라: 평가 슬롯 cpu4에서 sac s1, dqn s2, a2c s3가 VM 부팅 실패(ToPA allocation failure, 메모리 단편화)로 4초 만에 종료(잘못 DONE 표시) → 디렉터리 삭제, bandit s3 종료 후 같은 슬롯에서 compact+최대 3회 재시도로 재실행(scripts/rerun_failed_evals.sh).

## 2026-11-30 확인(confirmatory) 실험 계획
- 후보 선택 규칙(고정): 학습형 arm {ppo, ppo_res, a2c, dqn, sac, bandit} 중 본 평가 3시드(1–3) 평균 AUC가 가장 높은 1개. (선택은 탐색 단계 결과로만, 확인 데이터는 선택에 쓰지 않음.)
- 확인 설계: 후보 vs rule vs random, **새 시드 4·5·6**. 후보가 학습형이면 정책도 새로 학습(학습 시드 4–6, 동일 설정 1M step) 후 평가 시드 s ↔ 정책 시드 s. 평가 3h, 기존과 동일 하네스·풀·시드 디렉터리.
- 주 가설(단측): 후보 AUC > rule, 후보 AUC > random. 판정: 3시드 bootstrap 95% CI 하한 > 0. 보조: 최종 edge, S1, S2, 결정적 재생 커버리지(가능하면).
- 보고: 탐색 단계(전 arm·전 변형)는 모두 표에 공개하고, 주장은 확인 단계 결과로만 함.
- 11-30 20:1x 인프라: 확인 평가 9개 전부 시작 직후 QEMU SIGABRT(nyx_device_state_serialize fwrite 실패) — 디스크 100%(남은 347MB). 원인: 학습 run마다 남은 VM 스냅샷(~4.5GB×다수, 총 165GB). 스냅샷 일괄 삭제(→166GB 여유), train_ppo.sh 종료 시 스냅샷 삭제 추가, 확인 평가만 재실행(scripts/confirm_eval.sh). 학습(sac s4–6)은 정상 완료분 사용.
- 12-01 확인 실험 완료: 주 가설 기각(sac AUC가 rule·random보다 유의하게 높지 않음). 보조 S1 우위는 재현.
- 12-07 추가 기록: (1) rule 평가 설정은 rule_p=1.0(configs/rl/eval_rule.json, 모든 rule 평가 실행의 worker config 확인) — 처음 계획한 0.9와 다름. (2) 보상의 cov_global은 worker 프로세스별 global_seen이며 기준 실행 edge를 넣지 않음. (3) 1M 스텝 gradient step: PPO ~15.6k, DQN·SAC ~3.9k, A2C ~440. 결과 해석에 반영(발표 p.13·18·19·21·33).
- 12-08 추가 기록: S1은 INSERT_PRODUCER 선택 비율과 연동(3h 33실행 Spearman 0.82, results/eval/op_share_s1.json) → 결론을 "체인 생성 연산을 더 자주 고르도록 학습"으로 한정. SAC는 엔트로피 3.6이지만 INSERT_PRODUCER 0.08→0.12(균등 아님). PPO-res−rule 재실행 AUC +1.0k는 재실행 편차 범위. RQ2 판정 '판단 불가(confound)'. 탐색 단계의 보상·설정 수정은 부분 평가 결과를 보고 조정한 것(adaptive design).
