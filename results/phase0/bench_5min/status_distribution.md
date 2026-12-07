# 파일럿 NTSTATUS 분포 (자동 생성: `kafl_fuzzer/rl/analyze_pilot.py`)

입력 run: `/dev/shm/kafl_bench`

이름 출처: `/usr/share/mingw-w64/include/ntstatus.h` (MS-ERREF와 동일 코드값의 심볼 이름). 이름 없는 코드는 `?`.

## 실행 요약

| run | execs | NT 반환 호출 | NO_RETURN | win32k 호출 | crash/kasan | timeout | 완료 비율 |
|---|---|---|---|---|---|---|---|
| /dev/shm/kafl_bench | 3673 | 19315 | 0 | 32974 | 81 | 7 | 97.5% |
| **합계** | 3673 | 19315 | 0 | 32974 | 81 | 7 | 97.5% |

## 상위 30 상태값 (NT 반환 호출 기준, raw)

| 순위 | 값 | 이름 | 비율 | 누적 | 수동 분류 |
|---|---|---|---|---|---|
| 1 | 0xC000000D | STATUS_INVALID_PARAMETER | 30.45% | 30.45% | VAL_PARAM |
| 2 | 0xC0000008 | STATUS_INVALID_HANDLE | 25.81% | 56.26% | VAL_HANDLE |
| 3 | 0xC0000005 | STATUS_ACCESS_VIOLATION | 9.10% | 65.36% | VAL_POINTER |
| 4 | 0xC0000003 | STATUS_INVALID_INFO_CLASS | 8.31% | 73.67% | VAL_INFOCLASS |
| 5 | 0xC0000061 | STATUS_PRIVILEGE_NOT_HELD | 3.80% | 77.47% | OTHER |
| 6 | 0x80000002 | STATUS_DATATYPE_MISALIGNMENT | 3.01% | 80.49% | VAL_POINTER |
| 7 | 0xC00000F2 | STATUS_INVALID_PARAMETER_4 | 2.38% | 82.86% | VAL_PARAM |
| 8 | 0xC00000F4 | STATUS_INVALID_PARAMETER_6 | 2.23% | 85.09% | VAL_PARAM |
| 9 | 0xC0000002 | STATUS_NOT_IMPLEMENTED | 1.99% | 87.08% | OTHER |
| 10 | 0xC00000F0 | STATUS_INVALID_PARAMETER_2 | 1.83% | 88.92% | VAL_PARAM |
| 11 | 0xC00000F1 | STATUS_INVALID_PARAMETER_3 | 1.71% | 90.62% | VAL_PARAM |
| 12 | 0x00000000 | STATUS_SUCCESS | 1.29% | 91.91% | SUCCESS |
| 13 | 0xC019004E | STATUS_TRANSACTION_NOT_FOUND | 1.16% | 93.08% | OTHER |
| 14 | 0xC0000024 | STATUS_OBJECT_TYPE_MISMATCH | 1.09% | 94.17% | VAL_HANDLE |
| 15 | 0xC0000030 | STATUS_INVALID_PARAMETER_MIX | 0.98% | 95.14% | OTHER |
| 16 | 0xC0000078 | STATUS_INVALID_SID | 0.95% | 96.09% | OTHER |
| 17 | 0xC0190051 | STATUS_TRANSACTIONMANAGER_NOT_FOUND | 0.82% | 96.91% | OTHER |
| 18 | 0xC00000EF | STATUS_INVALID_PARAMETER_1 | 0.59% | 97.50% | VAL_PARAM |
| 19 | 0xC00000F5 | STATUS_INVALID_PARAMETER_7 | 0.41% | 97.92% | VAL_PARAM |
| 20 | 0xC00000BB | STATUS_NOT_SUPPORTED | 0.38% | 98.30% | OTHER |
| 21 | 0xC0000022 | STATUS_ACCESS_DENIED | 0.34% | 98.63% | OTHER |
| 22 | 0xC0000033 | STATUS_OBJECT_NAME_INVALID | 0.29% | 98.92% | OTHER |
| 23 | 0xC0000045 | STATUS_INVALID_PAGE_PROTECTION | 0.20% | 99.12% | OTHER |
| 24 | 0xC0000004 | STATUS_INFO_LENGTH_MISMATCH | 0.12% | 99.24% | VAL_LENGTH |
| 25 | 0xC0000017 | STATUS_NO_MEMORY | 0.12% | 99.36% | OTHER |
| 26 | 0xC0000019 | STATUS_NOT_MAPPED_VIEW | 0.09% | 99.45% | OTHER |
| 27 | 0xC0000428 | STATUS_INVALID_IMAGE_HASH | 0.08% | 99.53% | OTHER |
| 28 | 0xC000005C | STATUS_NO_IMPERSONATION_TOKEN | 0.08% | 99.61% | OTHER |
| 29 | 0x80000014 | STATUS_EA_LIST_INCONSISTENT | 0.07% | 99.67% | OTHER |
| 30 | 0x00000102 | STATUS_TIMEOUT | 0.06% | 99.74% | SUCCESS |

서로 다른 코드 수: **40**. 누적 비율을 덮는 상위 코드 수: 50%→2, 90%→11, 95%→15, 99%→23

## 수동 분류별 비율 (참고용 — 정책 입력 아님)

| 분류 | 호출 수 | 비율(NT 반환 호출) |
|---|---|---|
| SUCCESS | 268 | 1.39% |
| VAL_HANDLE | 5196 | 26.90% |
| VAL_POINTER | 2340 | 12.11% |
| VAL_LENGTH | 23 | 0.12% |
| VAL_PARAM | 7655 | 39.63% |
| VAL_INFOCLASS | 1605 | 8.31% |
| OTHER | 2228 | 11.54% |

### STATUS_INVALID_PARAMETER_1~12 실제 발생 횟수

| N | 횟수 |
|---|---|
| 1 | 114 |
| 2 | 354 |
| 3 | 330 |
| 4 | 459 |
| 5 | 6 |
| 6 | 431 |
| 7 | 80 |
| 8 | 0 |
| 9 | 0 |
| 10 | 0 |
| 11 | 0 |
| 12 | 0 |

합계 1774회 (9.185% of NT calls).

### 목록에 없는 상위 실패 코드 (분류 추가 검토용)

| 값 | 이름 | 비율 |
|---|---|---|
| 0xC0000061 | STATUS_PRIVILEGE_NOT_HELD | 3.80% |
| 0xC0000002 | STATUS_NOT_IMPLEMENTED | 1.99% |
| 0xC019004E | STATUS_TRANSACTION_NOT_FOUND | 1.16% |
| 0xC0000030 | STATUS_INVALID_PARAMETER_MIX | 0.98% |
| 0xC0000078 | STATUS_INVALID_SID | 0.95% |
| 0xC0190051 | STATUS_TRANSACTIONMANAGER_NOT_FOUND | 0.82% |
| 0xC00000BB | STATUS_NOT_SUPPORTED | 0.38% |
| 0xC0000022 | STATUS_ACCESS_DENIED | 0.34% |
| 0xC0000033 | STATUS_OBJECT_NAME_INVALID | 0.29% |
| 0xC0000045 | STATUS_INVALID_PAGE_PROTECTION | 0.20% |
| 0xC0000017 | STATUS_NO_MEMORY | 0.12% |
| 0xC0000019 | STATUS_NOT_MAPPED_VIEW | 0.09% |
| 0xC0000428 | STATUS_INVALID_IMAGE_HASH | 0.08% |
| 0xC000005C | STATUS_NO_IMPERSONATION_TOKEN | 0.08% |
| 0x80000014 | STATUS_EA_LIST_INCONSISTENT | 0.07% |

## 시스콜별 정보량

호출 20회 이상 관측된 시스콜 167개 중 항상 같은 상태만 나온 시스콜: **117개 (70.1%)**.

## 프로그램 내 위치별 실패율

| 위치(idx, 10=10+) | NT 호출 | 실패율 |
|---|---|---|
| 1 | 2059 | 99.0% |
| 2 | 1112 | 99.3% |
| 3 | 1032 | 99.9% |
| 4 | 1030 | 99.9% |
| 5 | 982 | 99.9% |
| 6 | 967 | 99.1% |
| 7 | 863 | 98.8% |
| 8 | 850 | 98.6% |
| 9 | 879 | 98.7% |
| 10 | 9541 | 98.0% |

실패 전파: P(실패 | 직전 NT 호출 실패) = 98.0% (n=6255), P(실패 | 직전 성공) = 100.0% (n=44)

## 중단 기준 판정 (§4.3, 잠정 기준)

- K1 = VAL_* / NT 반환 호출 = **87.08%** (기준 ≥ 20%) → 통과
- K2 = (VAL_HANDLE+VAL_LENGTH+VAL_POINTER+INVALID_PARAMETER_1..12) / 실패 = **49.00%** (기준 ≥ 10%) → 통과

## vocab

`status_vocab.json`: 개별 코드 26개 (상위 코드가 95.14% 덮음, 64개 상한 도달=False, rule 코드 강제 포함), 버킷 9개, 특수 토큰 4개, 총 39 토큰.
