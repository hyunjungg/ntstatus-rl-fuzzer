# 생성자 템플릿 검증 (2026-11-23, kafl debug ntstatus-verify, 깨끗한 스냅샷, 2라운드)
각 템플릿 = 생성자 1회 + NtClose(생성된 핸들). 둘 다 0x00000000이면 "진짜 핸들 생성" 확인.
- **SUCCESS 18/19**: NtAlpcCreatePort, NtCreateDirectoryObject, NtCreateEvent, NtCreateFile(\??\C:\Windows\Temp), NtCreateIoCompletion, NtCreateJobObject, NtCreateKeyedEvent, NtCreateMutant, NtCreateSemaphore, NtCreateThreadEx(suspended, nop), NtCreateTimer, NtCreateTimer2, NtCreateWaitCompletionPacket, NtDuplicateObject(현재 프로세스), NtOpenDirectoryObject(\BaseNamedObjects), NtOpenFile(\??\C:\Windows dir), NtOpenProcessToken, NtOpenProcessTokenEx — 생성자·NtClose 모두 0x0.
- 실패 1: NtCreateEventPair → 0xC0000002 (NOT_IMPLEMENTED, 최신 Windows에서 제거) → 제외.
- held-out 계열(Registry/Transaction/Memory_Section) 생성자는 의도적으로 제외(누수 방지).
파일: configs/producers/templates.json, 생성기 scripts/make_producer_templates.py, 로그 runs/producer_verify/repro.log

## 2차 확장 (2026-11-24 00:3x, MS 프로토타입 기반 수작업, 같은 검증 절차)
- 추가 16종 중 14종 SUCCESS: NtCreateDebugObject, NtCreateDirectoryObjectEx, NtCreateMailslotFile(\Device\Mailslot), NtCreatePort, NtCreateWaitablePort, NtCreateSymbolicLinkObject(무명), NtCreateProcessStateChange(현재 프로세스), NtCreateThreadStateChange(현재 스레드), NtGetNextProcess, NtOpenEvent(\KernelObjects\LowMemoryCondition), NtOpenSession(\KernelObjects\Session1), NtOpenPartition(\KernelObjects\MemoryPartition0), NtOpenSymbolicLinkObject(\??\C:), NtOpenProcess(PID 4, QUERY_LIMITED).
- 실패 제외: NtCreateIRTimer(0xC000000D), NtCreateNamedPipeFile(0x80000002 DATATYPE_MISALIGNMENT — 버퍼 정렬 문제 추정).
- 총 **32종** 검증 템플릿 (생성자·NtClose 모두 0x0).
- 템플릿 없는 생성자: 이름 있는 기존 객체가 필요한 NtOpenMutant/Semaphore/Timer/IoCompletion/JobObject, 특권·복잡 인자(NtCreateToken, Partition, WorkerFactory, IoRing, Profile, PrivateNamespace, ALPC connect 등).

## 생성자 시드 (2026-11-24 00:5x)
- scripts/make_producer_seeds.py → 생성자 시드 93개 (템플릿 31종 × 3: 생성자 + 같은 객체 종류 소비자 1~3개, 핸들 고정). 이 93개는 평가에 쓴 configs/producers/seeds_v6/에 그대로 포함.
- VM 검증(2라운드): 93/93 정상 종료, 생성자 93/93 SUCCESS, 소비자 145/154(94%)가 INVALID_HANDLE/OBJECT_TYPE_MISMATCH 없이 핸들 통과.
- 모든 arm(default 포함)에 --seed-dir로 동일 적용 (run_kafl.sh, train_ppo.sh). kickstart 무작위 시드는 그대로 병행.
