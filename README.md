# NTSTATUS 피드백 기반 RL Mutation Scheduler

- Windows 커널 시스콜 퍼저(kAFL/Nyx)에서 **mutation 연산 선택을 RL 정책으로 대체**한 강화학습 수업 프로젝트
- 정책은 각 시스콜이 돌려준 NTSTATUS를 관측하고, 다음에 고칠 호출·인자·핸들을 선택함

- 발표 자료: [`report/RL_project_NTSTATUS.pdf`](report/RL_project_NTSTATUS.pdf) · [`.pptx`](report/RL_project_NTSTATUS.pptx)
- 학습된 모델: [`models/`](models/) — 27개 정책 파일(각 약 80KB). 파일을 열고 **Download raw file**로 받거나 저장소 전체를 clone
- 학번 / 이름: 320260084 / 고현정 (서강대학교 컴퓨터공학과)
- GitHub: https://github.com/hyunjungg/ntstatus-rl-fuzzer

## 핵심 결과

- 시드 3개, multiple comparison 보정 없음 → 모든 결과는 **exploratory**임
- 구간은 seed-paired 95% t-interval(df = 2)
- 가설과 이후 변경 사항은 [`results/research_log.md`](results/research_log.md)에 기록함

| 연구 질문 | 결과 | 판정 |
|---|---|---|
| RQ1 주 가설: PPO > rule·random (coverage AUC) | PPO − rule −1.1k, PPO − random −2.3k (replay 기준) | **기각** |
| RQ2 multi-step 효과 (계획: PPO vs γ=0 → 실제: PPO vs LinUCB) | replay AUC +2.9k [+1.0k, +4.7k] | 판단 불가 (confound: LinUCB는 사전학습 없음) |
| RQ3 일반화 (held-out 시스콜 계열) | PPO − random +0.5k [−2.7k, +3.6k] (in-fuzz 집계) | 판단 불가 (statistical power 부족) |
| RQ4 NTSTATUS 기여 (PPO vs nostatus) | S2 +0.12 [−0.16, +0.39], S4 −4.3k [−11.8k, +3.2k] | 판단 불가 (지표끼리 방향이 엇갈림) |

보조 지표(평가 전에 추가): 유효한 producer→consumer chain diversity S1

| 비교 | S1 차이 [paired t 95%] | 시드별 차이 |
|---|---|---|
| 3h 평가: PPO-residual − rule / − random | +60 [+29, +91] / +62 [+47, +76] | +59, +48, +73 / +66, +55, +64 |
| 12h 평가: PPO-residual − rule / − random | +50 [+12, +89] / +70 [+5, +135] | +68, +39, +44 / +98, +66, +46 |
| 확인 실험(새 시드 4–6): SAC − rule / − random | +23 [+4, +41] / +29 [+4, +54] | +30, +23, +15 / +41, +24, +23 |

- S1은 보상의 "new valid chain bonus"가 직접 겨냥하는 목표이고, rule·random은 이를 최적화하지 않음 → 보상한 목표를 학습했다는 뜻이지, 퍼징 성능 우위를 뜻하지는 않음
- 순수 PPO의 S1은 시드 2에서 역전되고, chain 비율 S2는 rule보다 낮음(−0.17 [−0.33, −0.02]). S1은 LinUCB(268)·PPO-nostatus(249)도 PPO-residual(255)과 비슷함
- S1은 정책이 INSERT_PRODUCER(검증된 producer 템플릿 삽입)를 고르는 비율을 따라감(3h 33개 실행 Spearman ρ = 0.82, [`scripts/op_share_s1.py`](scripts/op_share_s1.py) → `results/eval/op_share_s1.json`)
  - 비율: random 0.08, SAC 0.12, A2C 0.23. PPO 시드 2는 0.04로 수렴해 S1이 179
  - 즉 정책은 chain을 만드는 연산을 더 자주 고르도록 학습했고, state에 따라 다르게 고르는지는 검증하지 못함
  - 예외: PPO-residual은 비율이 random과 같은 0.08인데 S1이 255 vs 194로 높음
- Coverage는 퍼징이 끝난 corpus를 Intel PT로 replay해 측정함(30개 실행, `scripts/replay_*.{sh,py}`, kAFL 패치 `code/patches/kafl_cov_replay.patch`)
  - in-fuzz kAFL 집계에는 QEMU 재시작 직후 재현되지 않는 edge가 5~13k씩 섞여 rule이 1위처럼 보였음([`results/eval/why_rule.md`](results/eval/why_rule.md))
- Replay 기준 3h: PPO-residual ≈ rule ≈ random (AUC 차이 2% 이내, PPO-residual − rule +1.0k는 같은 corpus replay 편차 ±1.5k 범위), 순수 RL(PPO·SAC·A2C)은 rule보다 2~3% 낮음. 12h는 모든 쌍의 구간이 0을 포함
- Seed-paired 비교(t-interval, df = 2)는 참고용. 모든 arm이 같은 초기 corpus를 쓰므로 pairing의 근거가 약함: [`scripts/paired_stats.py`](scripts/paired_stats.py) → `results/eval/paired_stats.json`

## MDP 요약

| 요소 | 설계 |
|---|---|
| State | 호출별 NTSTATUS 토큰(상위 코드 ≤64개 + severity×facility bucket), 시스콜/인자/핸들 dependency feature, 진행도(progress) |
| Action | 현재 프로그램에 대한 후보 mutation(≤64개): MUTATE, MUTATE_HANDLE, INSERT_PRODUCER, ADD_CALL, INSERT, REMOVE |
| Reward | log1p(VM별 누적 신규 edge)/Z + rare edge bonus + β·Δ(입력 검증을 통과한 호출 수) shaping + new valid chain bonus, 실행 시간 보정 (shaping·chain 항은 NTSTATUS로 계산) |
| Episode | 시드 하나에 mutation 8 step, γ = 0.99 |

## 저장소 구조

```
code/rl/                 직접 구현한 RL 모듈 (kafl_fuzzer/rl/ 사본)
  policy.py              후보 집합 scoring 정책 (shared scorer + softmax, 19k 파라미터)
  learner.py             PPO / A2C learner (KL regularization, residual prior 포함)
  dqn_learner.py         Double DQN
  sac_learner.py         SAC-Discrete (twin Q, 자동 α)
  strategies.py          default / random / rule / LinUCB / RL 전략
  episode.py             episode 실행, reward 계산
  features.py actions.py status.py   state feature, 후보 action, NTSTATUS vocabulary
code/patches/            kAFL fuzzer·하네스 변경 전체 (main..rl-ntstatus diff)
configs/rl/              학습·평가 설정 (train_*.json, eval_*.json)
scripts/                 학습·평가·분석 스크립트
models/                  학습된 정책 (<arm>_s<seed>_policy.pt, 각 약 80KB)
results/                 평가 결과, 연구 노트(research_log.md), 분석 노트
report/                  발표 자료 (PDF, PPTX)
```

## 실행 방법

### 1. 환경

> **참고**
> - Windows 11 이미지는 Microsoft 라이선스 때문에 저장소에서 직접 제공하기 어려움 → 아래 "Windows 11 VM 이미지 준비"에 따라 직접 다운로드
> - 패치는 수정한 kAFL 기준이라 upstream kAFL에는 그대로 적용되지 않을 수 있음
> - 스크립트는 프로젝트 경로를 `ROOT` 상수로 고정함(아래 참고). 단위 테스트도 패치를 적용한 kAFL에서만 실행됨
> - 학습된 정책(`models/`), 모든 평가 수치(`results/`), 분석 스크립트(`scripts/`)는 저장소에 포함됨

- Linux + Nyx 커널, Intel PT를 지원하는 CPU, kAFL 설치
- Windows 11 VM 이미지와 하네스 `NtExecutor.exe` (하네스는 `code/patches/examples_rl-ntstatus.patch` 적용 후 빌드)
- kAFL fuzzer에 `code/patches/kafl_fuzzer_rl-ntstatus.patch`, examples에 `code/patches/examples_rl-ntstatus.patch` 적용
- Replay coverage 측정(`kafl cov`)에는 `code/patches/kafl_cov_replay.patch`를 추가로 적용 (warm-up, round-robin 분배, decode 분리)
- GPU 불필요. 모든 학습은 CPU로 진행함

```bash
cd kAFL/kafl/fuzzer && git apply ../../../code/patches/kafl_fuzzer_rl-ntstatus.patch && pip install -e .
patch -p1 < ../../../code/patches/kafl_cov_replay.patch   # replay coverage 측정용
cd ../examples      && git apply ../../../code/patches/examples_rl-ntstatus.patch
cd windows_x86_64   && make kafl          # 하네스 빌드 + VM 준비
```

#### Windows 11 VM 이미지 준비

1. Microsoft 공식 페이지에서 Windows 11 ISO 다운로드: https://www.microsoft.com/en-us/software-download/windows11 ("Download Windows 11 Disk Image (ISO) for x64 devices")
2. 실험 환경은 Windows 11 22H2(빌드 22621.382, `Win11_22H2_English_x64.iso`, SHA256 `5C69E6F486BC4BDAE91557DE161008458EAA40D40468C34DBBD9078952108D0A`)
   - 공식 페이지는 최신 버전을 제공함. 다른 빌드를 쓰면 시스콜 번호가 달라져 시스콜 타입 JSON(`22h2.22621.382_Types_26_Apr.json`)을 해당 빌드에 맞게 다시 만들어야 할 수 있음
3. 받은 ISO를 packer 템플릿의 `iso/` 폴더에 넣고 VM 이미지 빌드
   - Makefile은 `iso/`에 같은 이름·체크섬의 파일이 있으면 다운로드를 건너뜀
   - 다른 버전의 ISO라면 `win11_22621.382.pkrvars.hcl`의 `iso_url`(파일 이름)과 `iso_checksum`을 그 파일에 맞게 수정

```bash
cd kAFL/kafl/examples/templates/win11_22621.382
cp ~/Downloads/Win11_22H2_English_x64.iso iso/
make build      # packer로 VM 이미지 생성
make import     # vagrant box(kafl_win11_22621.382)로 등록
```

- 스크립트는 프로젝트 루트를 `ROOT=/home/hyunjung/work/Winkernel_RL`로 가정함. 다른 경로에서 쓰려면 각 스크립트의 `ROOT`를 수정

### 2. 학습
```bash
# variant: ppo | ppo_nostatus | ppo_res | a2c | dqn | sac ...
scripts/train_ppo.sh ppo_res 1
LEARNER=kafl_fuzzer.rl.dqn_learner scripts/train_ppo.sh dqn 1
LEARNER=kafl_fuzzer.rl.sac_learner scripts/train_ppo.sh sac 1
```
- VM 3대(4GB)로 1M step 학습, 결과 정책은 `results/train/<variant>_s<seed>_policy.pt`에 저장됨

### 3. 평가 (3시간 × 3 시드)
```bash
scripts/eval_all.sh                              # default / random / rule / ppo 계열
scripts/confirm.sh                               # 확인 실험 (새 시드 4–6)
kAFL/kafl/.venv/bin/python scripts/final_analysis.py main   # S1, S2, S4 + bootstrap CI
```

### 4. Replay coverage 측정
```bash
setsid nohup scripts/replay_batch.sh > runs/cov/b_batch.log 2>&1 &   # corpus를 Intel PT로 replay (VM 3대, 중단 후 이어서 실행 가능)
kAFL/kafl/.venv/bin/python scripts/replay_cov_analysis.py           # results/eval/replay_cov.json + bootstrap CI
```
- 실행 하나(입력 3~5천 개)에 약 20~30분 소요
- 실행별 edge 집합(npz, 총 2.2GB)은 용량 때문에 저장소에서 제외, 요약은 `results/eval/replay_cov.json`에 있음

- 학습된 모델로 평가만 하려면 [`models/`](models/)의 파일을 `results/train/`에 복사한 뒤 `eval_all.sh` 실행

| 모델 파일 | 알고리즘 |
|---|---|
| [`ppo_s{1,2,3}_policy.pt`](models/) | PPO |
| [`ppo_res_s{1,2,3}_policy.pt`](models/) | PPO-residual (rule prior + 학습된 residual) |
| [`a2c_s*`](models/) · [`dqn_s*`](models/) · [`sac_s*`](models/) | A2C · Double DQN · SAC-Discrete (SAC는 확인 실험 시드 4–6 포함) |
| [`ppo_nostatus_s*`](models/) · [`ppo_bc_s*`](models/) · [`ppo_res_st_s*`](models/) | ablation / 변형 |

- 학습 곡선 로그(보상, entropy, KL, clip fraction, explained variance): `results/train/<arm>_s<seed>_train_log.csv`

### 5. 테스트
```bash
cd kAFL/kafl/fuzzer && python -m pytest kafl_fuzzer/tests/test_rl_*.py kafl_fuzzer/tests/test_ntstatus.py
```

## 평가 지표
- **Coverage AUC (replay)**: 퍼징이 끝난 corpus를 Intel PT로 replay해 얻은 unique 커널 edge 수 곡선의 면적 / 시간 (in-fuzz kAFL 집계는 VM 재시작 artifact 때문에 쓰지 않음)
- **S1**: producer와 consumer가 모두 성공한, 서로 다른 (producer, consumer) 시스콜 쌍의 수
- **S2**: corpus 중 유효한 chain을 포함한 입력의 비율
- **S4**: 실행 횟수 기준 coverage AUC
- 비교는 seed bootstrap 95% CI(10k)와 seed-paired 95% t-interval(`scripts/paired_stats.py`)을 함께 계산함. n = 3에서는 bootstrap 구간이 좁게 나오므로 결론에는 t-interval을 사용

## 참고
- 하이퍼파라미터 비교(γ, β·λ, entropy coefficient, 학습 step 수)와 학습 진단: 발표 자료 p.21–22, [`results/train/v5/c3_report.md`](results/train/v5/c3_report.md)
- 정책의 후보 특징에는 대상 시스콜 ID가 없고, 시스콜 정보는 프로그램 전체 context(embedding 평균)로만 들어감(`code/rl/features.py`, `code/rl/policy.py`)
- 평가는 실행당 VM 1대, 3개 실행을 동시에 수행(학습은 실행당 3대). 평가 설정의 strategy seed는 1로 고정이고, 시드마다 달라지는 것은 kAFL 시드와 정책 파일
- 구현 단순화: DQN·SAC는 8 step 끝을 terminal로 처리하고, A2C는 비동기 worker의 약간 stale한 rollout(평균 0.3 policy version 차이)을 보정 없이 사용
- 학습량: 1M step 동안 gradient step은 PPO 약 15.6k, DQN·SAC 약 3.9k, A2C 약 440(`results/train/*_train_log.csv`) → A2C·SAC는 충분히 학습되지 않은 상태의 결과
- 신규 edge 보상은 VM(worker 프로세스)별로 누적하며, episode의 baseline 실행(mutation 전 시드)에서 나온 edge는 누적에 넣지 않음(`code/rl/episode.py`) → 시드가 원래 갖던 edge가 첫 행동의 보상으로 잡힐 수 있음
- rule baseline 평가 설정은 `rule_p = 1.0`(`configs/rl/eval_rule.json`, 처음 계획 0.9에서 변경)
- Reward hacking 사례 8건과 수정 과정: [`results/research_notes.md`](results/research_notes.md)
- In-fuzz coverage 집계 검증(VM 재시작 artifact)과 replay 결과: [`results/eval/why_rule.md`](results/eval/why_rule.md)
- 연구 계획, 변경 이력, 인프라 이슈: [`results/research_log.md`](results/research_log.md)
- 기반 퍼저: [kAFL](https://github.com/IntelLabs/kAFL)
