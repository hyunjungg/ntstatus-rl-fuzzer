# 파일럿 NTSTATUS 분포 (자동 생성: `kafl_fuzzer/rl/analyze_pilot.py`)

입력 run: `/home/hyunjung/work/Winkernel_RL/runs/pilot/seed1`, `/home/hyunjung/work/Winkernel_RL/runs/pilot/seed2`, `/home/hyunjung/work/Winkernel_RL/runs/pilot/seed3`

이름 출처: `/usr/share/mingw-w64/include/ntstatus.h` (MS-ERREF와 동일 코드값의 심볼 이름). 이름 없는 코드는 `?`.

## 실행 요약

| run | execs | NT 반환 호출 | NO_RETURN | win32k 호출 | crash/kasan | timeout | 완료 비율 |
|---|---|---|---|---|---|---|---|
| /home/hyunjung/work/Winkernel_RL/runs/pilot/seed1 | 496307 | 1246010 | 33 | 3462741 | 579 | 852 | 99.5% |
| /home/hyunjung/work/Winkernel_RL/runs/pilot/seed2 | 484904 | 973157 | 31 | 2184712 | 561 | 936 | 99.5% |
| /home/hyunjung/work/Winkernel_RL/runs/pilot/seed3 | 499590 | 1187634 | 18 | 2970663 | 540 | 896 | 99.5% |
| **합계** | 1480801 | 3406801 | 82 | 8618116 | 1680 | 2684 | 99.5% |

## 상위 30 상태값 (NT 반환 호출 기준, raw)

| 순위 | 값 | 이름 | 비율 | 누적 | 수동 분류 |
|---|---|---|---|---|---|
| 1 | 0xC0000008 | STATUS_INVALID_HANDLE | 34.79% | 34.79% | VAL_HANDLE |
| 2 | 0xC000000D | STATUS_INVALID_PARAMETER | 25.68% | 60.47% | VAL_PARAM |
| 3 | 0xC0000005 | STATUS_ACCESS_VIOLATION | 10.13% | 70.60% | VAL_POINTER |
| 4 | 0xC0000030 | STATUS_INVALID_PARAMETER_MIX | 3.64% | 74.24% | OTHER |
| 5 | 0xC0000061 | STATUS_PRIVILEGE_NOT_HELD | 3.28% | 77.52% | OTHER |
| 6 | 0xC0000003 | STATUS_INVALID_INFO_CLASS | 3.13% | 80.65% | VAL_INFOCLASS |
| 7 | 0xC0000034 | STATUS_OBJECT_NAME_NOT_FOUND | 2.19% | 82.84% | OTHER |
| 8 | 0xC00000F4 | STATUS_INVALID_PARAMETER_6 | 2.17% | 85.01% | VAL_PARAM |
| 9 | 0x00000000 | STATUS_SUCCESS | 2.11% | 87.12% | SUCCESS |
| 10 | 0xC00000F1 | STATUS_INVALID_PARAMETER_3 | 1.96% | 89.07% | VAL_PARAM |
| 11 | 0xC00000F2 | STATUS_INVALID_PARAMETER_4 | 1.60% | 90.67% | VAL_PARAM |
| 12 | 0xC0190051 | STATUS_TRANSACTIONMANAGER_NOT_FOUND | 1.24% | 91.91% | OTHER |
| 13 | 0xC0000002 | STATUS_NOT_IMPLEMENTED | 1.22% | 93.13% | OTHER |
| 14 | 0x80000002 | STATUS_DATATYPE_MISALIGNMENT | 1.18% | 94.32% | VAL_POINTER |
| 15 | 0xC019004E | STATUS_TRANSACTION_NOT_FOUND | 1.08% | 95.40% | OTHER |
| 16 | 0xC0000024 | STATUS_OBJECT_TYPE_MISMATCH | 0.61% | 96.01% | VAL_HANDLE |
| 17 | 0xC000000B | STATUS_INVALID_CID | 0.60% | 96.61% | OTHER |
| 18 | 0xC00000F0 | STATUS_INVALID_PARAMETER_2 | 0.51% | 97.13% | VAL_PARAM |
| 19 | 0xC00000BB | STATUS_NOT_SUPPORTED | 0.38% | 97.50% | OTHER |
| 20 | 0xC000023C | STATUS_NETWORK_UNREACHABLE | 0.33% | 97.84% | OTHER |
| 21 | 0xC0000078 | STATUS_INVALID_SID | 0.28% | 98.12% | OTHER |
| 22 | 0xC0000022 | STATUS_ACCESS_DENIED | 0.22% | 98.34% | OTHER |
| 23 | 0xC00000EF | STATUS_INVALID_PARAMETER_1 | 0.20% | 98.53% | VAL_PARAM |
| 24 | 0xC0000033 | STATUS_OBJECT_NAME_INVALID | 0.19% | 98.72% | OTHER |
| 25 | 0xC0000045 | STATUS_INVALID_PAGE_PROTECTION | 0.13% | 98.86% | OTHER |
| 26 | 0xC0000354 | STATUS_DEBUGGER_INACTIVE | 0.12% | 98.97% | OTHER |
| 27 | 0xC000009A | STATUS_INSUFFICIENT_RESOURCES | 0.11% | 99.08% | OTHER |
| 28 | 0xC0000019 | STATUS_NOT_MAPPED_VIEW | 0.10% | 99.18% | OTHER |
| 29 | 0x80000014 | STATUS_EA_LIST_INCONSISTENT | 0.10% | 99.28% | OTHER |
| 30 | 0xC0000039 | STATUS_OBJECT_PATH_INVALID | 0.09% | 99.36% | OTHER |

서로 다른 코드 수: **59**. 누적 비율을 덮는 상위 코드 수: 50%→2, 90%→11, 95%→15, 99%→27

## 수동 분류별 비율 (참고용 — 정책 입력 아님)

| 분류 | 호출 수 | 비율(NT 반환 호출) |
|---|---|---|
| SUCCESS | 73577 | 2.16% |
| VAL_HANDLE | 1206034 | 35.40% |
| VAL_POINTER | 385394 | 11.31% |
| VAL_LENGTH | 1367 | 0.04% |
| VAL_PARAM | 1098227 | 32.24% |
| VAL_INFOCLASS | 106549 | 3.13% |
| OTHER | 535653 | 15.72% |

### STATUS_INVALID_PARAMETER_1~12 실제 발생 횟수

| N | 횟수 |
|---|---|
| 1 | 6652 |
| 2 | 17482 |
| 3 | 66613 |
| 4 | 54586 |
| 5 | 2114 |
| 6 | 73855 |
| 7 | 2068 |
| 8 | 0 |
| 9 | 0 |
| 10 | 0 |
| 11 | 0 |
| 12 | 0 |

합계 223370회 (6.557% of NT calls).

### 목록에 없는 상위 실패 코드 (분류 추가 검토용)

| 값 | 이름 | 비율 |
|---|---|---|
| 0xC0000030 | STATUS_INVALID_PARAMETER_MIX | 3.64% |
| 0xC0000061 | STATUS_PRIVILEGE_NOT_HELD | 3.28% |
| 0xC0000034 | STATUS_OBJECT_NAME_NOT_FOUND | 2.19% |
| 0xC0190051 | STATUS_TRANSACTIONMANAGER_NOT_FOUND | 1.24% |
| 0xC0000002 | STATUS_NOT_IMPLEMENTED | 1.22% |
| 0xC019004E | STATUS_TRANSACTION_NOT_FOUND | 1.08% |
| 0xC000000B | STATUS_INVALID_CID | 0.60% |
| 0xC00000BB | STATUS_NOT_SUPPORTED | 0.38% |
| 0xC000023C | STATUS_NETWORK_UNREACHABLE | 0.33% |
| 0xC0000078 | STATUS_INVALID_SID | 0.28% |
| 0xC0000022 | STATUS_ACCESS_DENIED | 0.22% |
| 0xC0000033 | STATUS_OBJECT_NAME_INVALID | 0.19% |
| 0xC0000045 | STATUS_INVALID_PAGE_PROTECTION | 0.13% |
| 0xC0000354 | STATUS_DEBUGGER_INACTIVE | 0.12% |
| 0xC000009A | STATUS_INSUFFICIENT_RESOURCES | 0.11% |

## 시스콜별 정보량

호출 20회 이상 관측된 시스콜 470개 중 항상 같은 상태만 나온 시스콜: **171개 (36.4%)**.

## 프로그램 내 위치별 실패율

| 위치(idx, 10=10+) | NT 호출 | 실패율 |
|---|---|---|
| 1 | 636714 | 99.5% |
| 2 | 388794 | 98.2% |
| 3 | 289174 | 98.0% |
| 4 | 383885 | 97.5% |
| 5 | 312797 | 96.6% |
| 6 | 223675 | 97.6% |
| 7 | 178724 | 97.1% |
| 8 | 140895 | 96.4% |
| 9 | 127775 | 97.6% |
| 10 | 724368 | 97.4% |

실패 전파: P(실패 | 직전 NT 호출 실패) = 97.3% (n=803317), P(실패 | 직전 성공) = 99.1% (n=17942)

## 중단 기준 판정 (§4.3, 잠정 기준)

- K1 = VAL_* / NT 반환 호출 = **82.12%** (기준 ≥ 20%) → 통과
- K2 = (VAL_HANDLE+VAL_LENGTH+VAL_POINTER+INVALID_PARAMETER_1..12) / 실패 = **54.49%** (기준 ≥ 10%) → 통과

## vocab

`status_vocab.json`: 개별 코드 28개 (상위 코드가 95.40% 덮음, 64개 상한 도달=False, rule 코드 강제 포함), 버킷 11개, 특수 토큰 4개, 총 43 토큰.
`status_vocab_train.json`: train 풀 시스콜만으로 구축 (누수 방지).
