# C0 보고 — NTSTATUS 수집 경로 검증 (2026-11-22)

## 전달 경로
Nyx payload 버퍼 후반부 (offset 0x100000, 64 KiB). payload 페이지는 호스트 SHM에 MAP_SHARED + fast-reload 제외
(`kafl/qemu/nyx/memory_access.c:322-337`) → 스냅샷 복원 후에도 호스트가 실행 직후 읽을 수 있음. 아래 실측으로 확인.
구현: fuzzer `ec24cb6`, NtExecutor `c26c2ed` (+`43d0325` per-syscall hprintf 제거).

## 검증 테스트 (Win11 22H2 22621.382, `kafl debug --action ntstatus-verify`)
| 테스트 | 기대 | 결과 |
|---|---|---|
| NtClose(0xDEADBEEF) | 0xC0000008 STATUS_INVALID_HANDLE | 0xC0000008 |
| NtQuerySystemInformation(SystemBasicInformation, buf, 0, NULL) | 0xC0000004 STATUS_INFO_LENGTH_MISMATCH | 0xC0000004 |
| NtQuerySystemInformation(..., 64, NULL) (정상 호출) | NT_SUCCESS | 0x00000000 |
| 위 3개 연쇄 (idx/순서) | idx 1,2,3 순서대로 | 일치 |

같은 VM에서 2라운드(8회 실행), 매 실행 nonce 증가·completed=True — 스냅샷 복원을 거쳐도 해당 실행의 값만 읽힘.
NO_RETURN(크래시) 경로는 VM에서 미검증 (단위테스트만: `tests/test_ntstatus.py`).

## 5분 벤치 (default 전략, 1 VM, 근거: `bench_5min/`) — 파일럿 아님, 참고용
- 처리량: 기록된 실행 3,673회 / ~300 s ≈ **12 exec/s** (stats.csv 최고 41 exec/s), edges 30,209
- VM당 RSS 최대 **≈ 8.9 GB** (qemu_memory 4096 + 스냅샷 사본) → RAM 31 GB에서 **동시 VM 3개**가 상한
- 상태 미리보기: NT 반환 호출 중 SUCCESS 1.4%, VAL_* 87%, INVALID_PARAMETER_1..12 = 9.2%, 항상 같은 상태만 나온 시스콜 70%
  (3,673회 단일 run — 파일럿 결론으로 쓰지 않음)

## 호스트 이슈
- 첫 init 때 Nyx KVM `Cannot allocate main ToPA buffer!` → `topa_full` NULL deref oops (메모리 단편화, uptime 52일).
  drop_caches + compact_memory 후 order-10 블록 13 → 2164, 이후 정상. 실험 스크립트에서 run 시작 전 compaction 수행 예정.
- 커널 taint D (이번 부팅 중 KVM oops 누적 24회) — 본 실험 전 재부팅 권장.

## 다음 단계
파일럿: default 전략 3h × 3시드, `--status-log`. 동시 VM 3개 상한이라 3시드 병렬 → 약 3시간.
