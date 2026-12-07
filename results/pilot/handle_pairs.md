# 핸들 생산자 → 소비자 호환성 (corpus 기반, 자동 생성: `rl/analyze_handles.py`)

입력: `/home/hyunjung/work/Winkernel_RL/runs/pilot/seed1`, `/home/hyunjung/work/Winkernel_RL/runs/pilot/seed2`, `/home/hyunjung/work/Winkernel_RL/runs/pilot/seed3`. corpus(커버리지를 늘린 입력만) + 노드 metadata 상태 → **편향된 표본**.

노드 21524개, 생산자에 바인딩된 핸들을 받는 NT 소비자 호출 80160개.

## 소비자 결과 × 생산자 성공 여부

| 생산자 성공 | SUCCESS | INVALID_HANDLE | OBJECT_TYPE_MISMATCH | OTHER_FAIL | NO_RETURN | n |
|---|---|---|---|---|---|---|
| 예 | 3.6% | 0.0% | 37.3% | 59.0% | 0.0% | 83 |
| 아니오 | 0.2% | 32.6% | 0.1% | 67.2% | 0.0% | 80077 |

## (생산자, 소비자) 쌍별 결과 — 생산자가 성공한 경우만, n ≥ 5 (1쌍)

| 생산자 | 소비자 | n | SUCCESS | INVALID_HANDLE | TYPE_MISMATCH | OTHER |
|---|---|---|---|---|---|---|
| NtCreateDirectoryObject | NtOpenKeyTransacted | 6 | 0% | 0% | 100% | 0% |

결과 엔트로피 H(outcome) = -0.000 bit, 쌍을 알 때 H(outcome | pair) = 0.000 bit → 쌍 정보가 줄이는 불확실성 0.0%.
OBJECT_TYPE_MISMATCH가 한 번이라도 나온 쌍: 1 / 1.

해석 주의: 생산자 실패 시 소비자 INVALID_HANDLE은 전파 실패(호환성 정보 아님)이므로 쌍 표에서 제외했다.
