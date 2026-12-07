# C1 보고 — 파일럿 상태 분포 및 진행 판정 (2026-11-23)

데이터: default 전략, 3시드 × ~3h (seed2는 98.7%=10662s에서 SHM/socket error로 종료, 데이터 영향 미미).
근거: `results/pilot/status_distribution.md`, `status_vocab.json`, `handle_pairs.md`. 분석기 경로 버그 수정 `0fbf5bd`.

## 규모
- 총 실행 1,480,801회, NT 반환 호출 3,406,801, win32k 호출 8,618,116, NO_RETURN 82, crash(BugCheck) **0**, kasan 1,680, timeout 2,684.
- 완료 비율 99.5% (하네스가 프로그램 끝까지 실행).

## 상태 분포 (NT 반환 호출 기준)
| 코드 | 이름 | 비율 | 수동 분류 |
|---|---|---|---|
| 0xC0000008 | INVALID_HANDLE | 34.79% | VAL_HANDLE |
| 0xC000000D | INVALID_PARAMETER | 25.68% | VAL_PARAM |
| 0xC0000005 | ACCESS_VIOLATION | 10.13% | VAL_POINTER |
| 0xC0000030 | INVALID_PARAMETER_MIX | 3.64% | OTHER |
| 0xC0000003 | INVALID_INFO_CLASS | 3.13% | VAL_INFOCLASS |
| INVALID_PARAMETER_1..12 | (번호 있는 인자) | **6.56%** | VAL_PARAM |

- 수동 분류: SUCCESS 2.16%, VAL_HANDLE 35.40%, VAL_PARAM 32.24%, VAL_POINTER 11.31%, VAL_INFOCLASS 3.13%, VAL_LENGTH 0.04%, OTHER 15.72%.
- 서로 다른 코드 59개, 상위 2개가 50%·15개가 95%·27개가 99%를 덮음.

## 중단 기준 (§4.3)
- **K1 = VAL_* / NT 반환 = 82.12%** (기준 ≥ 20%) → **통과**
- **K2 = (VAL_HANDLE+VAL_LENGTH+VAL_POINTER+_1..12) / 실패 = 54.49%** (기준 ≥ 10%) → **통과**
- → **RQ0 지지. 파일럿 기준 진행 권장.**

## 연구에 중요한 관찰
1. **실패가 지배적 (성공 2.16%).** 개선 여지가 큼. NTSTATUS의 절대다수가 행동 연결 가능한 코드(INVALID_HANDLE, INVALID_PARAMETER, ACCESS_VIOLATION).
2. **INVALID_PARAMETER_N(번호 있음)이 6.56%** — 사전에 "거의 안 나온다"던 가설과 반대. 특정 인자를 직접 지목하므로 `PARAM_MATCH` 특징과 rule(`_N→MUTATE(i,N)`)에 실질 신호 있음. (처음 가설과 반대인 결과를 그대로 기록)
3. **핸들 생성자 성공률 0.357%** (211만 호출 중 7,533). 생성이 거의 다 실패 → 소비자 INVALID_HANDLE 연쇄. "생성자(=producer) 인자를 고치는 것이 핵심"이라는 방향을 뒷받침. 단 생성자가 성공한 83건에서도 소비자는 SUCCESS 3.6% / OBJECT_TYPE_MISMATCH 37.3% / OTHER_FAIL 59% → **생성 성공만으로 부족, 생성자-소비자 궁합도 문제**. 그러나 생성 성공 표본(83건)이 적어 쌍별 학습은 현 데이터로 불가 (RL 데이터에서 재분석).
4. **정보량 없는 시스콜 36.4%** (항상 같은 상태만 반환) → 나머지 63.6%는 상태가 변하므로 정책이 쓸 신호 존재.
5. **실패 전파**: P(실패|직전 실패)=97.3%, P(실패|직전 성공)=99.1%. 기저 실패율(97.8%)이 워낙 높아 직전 결과의 추가 설명력은 약함 → "실패 전파" 특징의 이득은 제한적일 수 있음(한계로 기록).
6. **BugCheck 0건.** 3시간 파일럿에서 커널 크래시 없음 → 크래시는 희소 지표. 보상의 crash bonus는 거의 작동 안 할 것 (cov 보상이 주력).

## 추가 분석 (C1 지시 반영)
### INVALID_PARAMETER_N 집중도 (6.56%, 223,370회)
상위 5개 시스콜이 **75.6%**를 차지, 총 31개 시스콜에 분포:
NtCreateSection 21.5%, NtLoadKeyEx 20.4%, NtCreateTimer 12.9%, NtCreateSectionEx 11.2%, NtOpenKeyEx 9.6%.
→ **상위 5개 중 4개가 핸들 생성자(Create/Load)**. "번호 있는 인자 실패"가 생성자에 몰려 있음 → 그 인자를 고치면
생성 성공 가능성이 커진다는 뜻으로, "생성자 인자 변이가 핵심"이라는 가설을 직접 뒷받침. rule/PARAM_MATCH가
이 소수 시스콜에서 특히 효과적일 것으로 예상.

### SUCCESS 비율 × 커버리지 (보상-해킹 감시 기준선)
- 신규 커버리지를 낸 실행의 평균 SUCCESS 비율 = **0.0240** (n=101,908)
- 신규 커버리지 없는 실행 = **0.0213** (n=1,184,769)
- 거의 차이 없음. 즉 **"성공률을 높이는 것"과 "커버리지를 늘리는 것"은 상관이 약함.**
  함의: 정책이 SUCCESS만 추구해도 커버리지로 이어지지 않음 → 학습 중 SUCCESS 비율이 급등하는데 커버리지가
  정체하면 보상 해킹 신호로 간주 (감시 기준선 = ~2.2%).

## vocab (`status_vocab.json`)
개별 코드 21개(상위 코드 + rule 강제 포함) + severity×facility 버킷 4개 + 특수 토큰 4개 = 29 토큰.
(RQ3 train/test 분할 확정 후 train 전용 vocab `status_vocab_train.json`을 따로 생성 예정 — 누수 방지.)

## 파일럿 중 수정 사항 (재현성)
- VEH 오탐 수정(8abd61e): 정보성 예외(0x40010006)를 크래시로 오신고하던 문제. kasan 대폭 감소.
- kasan을 보상·종료에서 제외(cd471d2): BugCheck만 terminal.
- 가드 페이지(8b05d9f)는 핸드셰이크 교착으로 revert(076c5e7).
- 하네스 재설치 교착: provision 후 수동 vagrant 조작 금지(메모리 기록).

## 제안 (C1 이후)
1. **진행.** 다음은 스모크(C2) → 학습 → 평가.
2. rule arm에 "실패한 생성자 → 그 생성자 인자 MUTATE" 규칙 추가 검토 (관찰 3 근거).
3. RQ3 train/test 계열 분할표를 결과 보기 전에 확정 (이름 접두사 기반: File/Reg/Process·Thread/Section·Memory/Token/Sync/ALPC/Transaction 등).
