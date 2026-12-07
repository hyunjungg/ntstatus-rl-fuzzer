# 실행 속도 분석 (2026-11-23, 본 평가 시드 1, 평가 설정 변경 없음)

## 질문
같은 3h에서 exec/s가 arm마다 크게 다름: rule 148, nostatus 144, g0 130, **ppo 85**, random 59. 원인은 정책 추론 비용인가, 프로그램 구성인가?

## 방법
status_log의 실행별 타임스탬프 차(dt, 단일 worker)를 실행에 포함된 시스콜 개수로 선형 회귀(ridge).
dt = 고정비(호스트 처리 + 스냅샷 복원) + Σ 시스콜별 비용 + arm 잔차. 잔차 = 시스콜로 설명 안 되는 arm 고유 오버헤드(정책 추론·특징 계산 포함).

## 결과
| arm | 평균 dt | 시스콜 부분 | **arm 잔차** |
|---|---|---|---|
| rule | 6.06 ms | 0.88 ms | −0.31 ms |
| random | 17.15 ms | 11.56 ms | +0.09 ms |
| ppo | 11.69 ms | 6.10 ms | +0.10 ms |
| ppo_g0 | 7.24 ms | 1.54 ms | +0.21 ms |
| ppo_nostatus | 6.39 ms | 0.86 ms | +0.04 ms |
고정비(절편) 5.49 ms/exec.

1. **정책 추론 비용은 무시할 수준** (잔차 ≤ 0.2 ms). 추론이 없는 random이 가장 느린 것도 같은 결론.
2. **속도 차이는 거의 전부 "어떤 시스콜을 부르냐"에서 옴.** 특히 **NtFilterToken 1회 ≈ 333 ms** (t-soft 타임아웃 근처까지 도는 느린 호출. canary KASAN 오탐의 최다 원인과 동일 시스콜).
   - 실행당 NtFilterToken 호출: random 0.028, **ppo 0.014**, rule 0.007, g0 0.004, nostatus 0.004
   - ppo 시스콜 시간 6.1 ms 중 ~4.5 ms가 NtFilterToken. 나머지 NtPropagationComplete(27 ms), NtTraceControl(18 ms), NtAdjustGroupsToken(346 ms, 드묾).
3. 시스콜 다양성(엔트로피)은 ppo 6.35 bits로 가장 높고 g0(5.36)·rule(5.08)은 소수 시스콜에 집중. 다양성 자체는 속도와 일관된 상관 없음(nostatus는 다양하지만 빠름) — 느린 특정 시스콜 회피 여부가 핵심.

## 해석 (기술 통계, 인과 아님)
- ppo는 random에 가까운 넓은 시스콜 분포를 유지하면서 느린 시스콜을 random의 절반만큼 부름 → exec/s가 random과 rule 사이.
- 보상(커버리지·희귀도)은 실행 1회 단위라 **시간 비용을 반영하지 않음** → 느린 시스콜을 피할 유인이 없음. nostatus/g0가 느린 시스콜을 덜 부르는 건 정책이 더 좁은 분포로 수렴한 부수 효과로 보임.
- 주 지표가 wall-clock AUC라 이 차이가 그대로 AUC에 반영됨. 보고서에 "실행당 edge" 보조 지표와 함께 명시.

## 후속 제안 (적용 안 함 — 평가 중 설정 변경 금지)
- (향후 연구) 보상에 실행 시간 패널티 또는 "초당 커버리지" 형태 반영.
- 보조 분석: 실행 횟수 기준 AUC(edges vs execs)를 arm별로 같이 보고.
