#!/usr/bin/env python3
"""Hand-written producer templates (train families only; Registry/Transaction/Memory_Section excluded
to avoid held-out leakage). Each template = one syscall dict in the harness JSON format whose first
out-handle is {"kind":"rsc","id":RSC}. Writes configs/producers/templates.json and one verify
program per template (producer + NtClose(handle)) into runs/producer_verify/inputs/."""
import json, os
ROOT = "/home/hyunjung/work/Winkernel_RL"
T = json.load(open(f"{ROOT}/kAFL/kafl/examples/windows_x86_64/type/22h2.22621.382_Types_26_Apr_v4.json"))
SN = {k.split("!")[1]: v["sysnum"] for k, v in T.items() if k.startswith("ntdll!")}
AN = {k.split("!")[1]: v["argnum"] for k, v in T.items() if k.startswith("ntdll!")}

def q(v): return {"kind": "qword", "val": v & 0xFFFFFFFFFFFFFFFF}
def d(v): return {"kind": "dword", "val": v}
NULL = {"kind": "ptr", "isNull": True, "size": 8}
def out(): return {"kind": "ptr", "size": 8, "isNull": False, "val": {"kind": "rsc", "isPseudo": False, "id": 1}}
def buf(n): return {"kind": "ptr", "size": n, "isNull": False}
def ustr(s):
    b = len(s) * 2
    return {"kind": "ptr", "size": 16, "isNull": False, "val": {"kind": "struct", "val": [
        {"kind": "word", "val": b, "offset": 0}, {"kind": "word", "val": b + 2, "offset": 2},
        {"kind": "ptr", "size": 520, "isNull": False, "val": {"kind": "string", "val": s}, "offset": 8}]}}
def oa(name=None, attrs=0x40):   # OBJ_CASE_INSENSITIVE
    f = [d(48) | {"offset": 0}, q(0) | {"offset": 8},
         (ustr(name) if name else NULL) | {"offset": 16}, d(attrs) | {"offset": 24},
         q(0) | {"offset": 32}, q(0) | {"offset": 40}]
    return {"kind": "ptr", "size": 48, "isNull": False, "val": {"kind": "struct", "val": f}}
def large(v): return {"kind": "ptr", "size": 8, "isNull": False, "val": q(v)}
FUNC = {"kind": "funcptr"}
MAX = 0x02000000  # MAXIMUM_ALLOWED

TPL = {
 "NtCreateEvent":        [out(), d(0x1F0003), NULL, d(0), d(0)],
 "NtCreateMutant":       [out(), d(0x1F0001), NULL, d(0)],
 "NtCreateSemaphore":    [out(), d(0x1F0003), NULL, d(0), d(1)],
 "NtCreateTimer":        [out(), d(0x1F0003), NULL, d(0)],
 "NtCreateIoCompletion": [out(), d(0x1F0003), NULL, d(0)],
 "NtCreateJobObject":    [out(), d(0x1F001F), NULL],
 "NtCreateEventPair":    [out(), d(0x1F0000), NULL],
 "NtCreateKeyedEvent":   [out(), d(0xF0003), NULL, d(0)],
 "NtCreateWaitCompletionPacket": [out(), d(0x1F0003), NULL],
 "NtCreateDirectoryObject": [out(), d(0xF000F), oa()],
 "NtOpenProcessToken":   [q(-1), d(MAX), out()],
 "NtOpenProcessTokenEx": [q(-1), d(MAX), d(0), out()],
 "NtDuplicateObject":    [q(-1), q(-1), q(-1), out(), d(0), d(0), d(2)],
 "NtOpenDirectoryObject": [out(), d(MAX), oa("\\BaseNamedObjects")],
 "NtOpenFile":           [out(), d(0x100001), oa("\\??\\C:\\Windows"), buf(16), d(7), d(0x21)],
 "NtCreateFile":         [out(), d(0xC0100000), oa("\\??\\C:\\Windows\\Temp\\kafl_prod.tmp"), buf(16),
                          NULL, d(0x80), d(7), d(3), d(0x60), NULL, d(0)],
 "NtCreateThreadEx":     [out(), d(0x1FFFFF), NULL, q(-1), FUNC, q(0), d(1), q(0), q(0), q(0), NULL],
 "NtAlpcCreatePort":     [out(), NULL, NULL],
 "NtCreateTimer2":       [out(), NULL, NULL, d(0), d(0x1F0003)],
 "NtCreateIRTimer":      [out(), q(0), d(0x1F0003)],
 "NtCreateDebugObject":  [out(), d(0x1F000F), NULL, d(1)],
 "NtCreateDirectoryObjectEx": [out(), d(0xF000F), oa(), q(0), d(0)],
 "NtCreateNamedPipeFile": [out(), d(0xC0100000), oa("\\Device\\NamedPipe\\kafl_pipe"), buf(16), d(3), d(3), d(0x20),
                           d(0), d(0), d(0), d(1), d(4096), d(4096), large(-10000000)],
 "NtCreateMailslotFile": [out(), d(0x80100000), oa("\\Device\\Mailslot\\kafl_slot"), buf(16), d(0x20), d(0), d(0), large(-1)],
 "NtCreateSymbolicLinkObject": [out(), d(0xF0001), oa(), ustr("\\??\\C:\\Windows")],
 "NtCreatePort":         [out(), oa(), d(0), d(0x148), d(0)],
 "NtCreateWaitablePort": [out(), oa(), d(0), d(0x148), d(0)],
 "NtCreateProcessStateChange": [out(), d(0x1F0003), NULL, q(-1), q(0)],
 "NtCreateThreadStateChange":  [out(), d(0x1F0003), NULL, q(-2), q(0)],
 "NtGetNextProcess":     [q(0), d(0x1000), d(0), d(0), out()],
 "NtOpenEvent":          [out(), d(0x100001), oa("\\KernelObjects\\LowMemoryCondition")],
 "NtOpenSession":        [out(), d(MAX), oa("\\KernelObjects\\Session1")],
 "NtOpenPartition":      [out(), d(MAX), oa("\\KernelObjects\\MemoryPartition0")],
 "NtOpenSymbolicLinkObject": [out(), d(1), oa("\\??\\C:")],
 "NtOpenProcess":        [out(), d(0x1000), oa(), {"kind": "ptr", "size": 16, "isNull": False, "val": {"kind": "struct", "val": [q(4) | {"offset": 0}, q(0) | {"offset": 8}]}}],
}
tpl = {}
os.makedirs(f"{ROOT}/runs/producer_verify/inputs", exist_ok=True)
for name, args in TPL.items():
    if name not in SN:
        print("skip (not in json):", name); continue
    if len(args) != AN[name]:
        print(f"skip {name}: argnum {len(args)} != json {AN[name]}"); continue
    sc = {"name": "ntdll!" + name, "sysnum": SN[name], "argnum": AN[name]}
    for i, a in enumerate(args, 1): sc[f"arg{i}"] = a
    tpl[name] = sc
    close = {"name": "ntdll!NtClose", "sysnum": SN["NtClose"], "argnum": 1,
             "arg1": {"kind": "retval", "isPseudo": False, "id": 1}}
    prog = {"uid": f"prod_{name}", "syscalls": [dict(sc, idx=1), dict(close, idx=2)]}
    json.dump(prog, open(f"{ROOT}/runs/producer_verify/inputs/{name}.json", "w"))
json.dump(tpl, open(f"{ROOT}/configs/producers/templates.json", "w"), indent=1)
print(len(tpl), "templates:", sorted(tpl))
