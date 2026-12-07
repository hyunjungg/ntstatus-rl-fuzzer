#!/usr/bin/env python3
"""One-shot health check of the running PPO training (used by the 10-min loop)."""
import csv, glob, json, os, re, subprocess, time
import numpy as np
T = "/home/hyunjung/work/Winkernel_RL/runs/train"
OPS = ['MUTATE', 'MUTATE_HANDLE', 'INSERT_PRODUCER', 'ADD_CALL', 'INSERT', 'REMOVE']
prog = open(f"{T}/progress.log").read().split("\n") if os.path.exists(f"{T}/progress.log") else []
starts = [l for l in prog if l.startswith("start")]
done = [l.split()[1] for l in prog if l.startswith("end")]
var = starts[-1].split()[1] if starts else None
print("progress:", [l for l in prog if l.strip()][-4:])
q = subprocess.run("ps -C qemu-system-x86_64 -o rss=,args=", shell=True, capture_output=True, text=True).stdout.strip().splitlines()
print(f"qemu: {len(q)} procs, RSS GB={[round(int(x.split()[0])/1048576,1) for x in q]}")
if var:
    R = f"{T}/{var}"
    tl = f"{R}/work/rl/train_log.csv"
    if os.path.exists(tl):
        r = list(csv.DictReader(open(tl)))
        if r:
            L = r[-1]
            age = time.time() - float(L['time'])
            st = int(L['total_steps'])
            import datetime
            t_start = datetime.datetime.fromisoformat(starts[-1].split()[2]).timestamp()
            rate = st / max(time.time() - t_start, 1)
            eta_var = (1000000 - st) / max(rate, 1e-9)
            remain = [v for v in [f"{v}_s{s}" for s in (1,2,3) for v in ("ppo","ppo_g0","ppo_nostatus")] if v not in done and v != var]
            eta_all = eta_var + len(remain) * 1000000 / max(rate, 1e-9)
            ev = [round(float(x['explained_var']), 2) for x in r[-6:]]
            vl = [round(float(x['vloss']), 2) for x in r[-6:]]
            en = [round(float(x['entropy']), 2) for x in r[-6:]]
            ops = {o: round(float(L.get('op_' + o, 0)), 2) for o in OPS}
            print(f"[{var}] v={L['version']} steps={st}/1000000 ({100*st/1000000:.0f}%) last_update {age/60:.1f} min ago, rate {rate*3600:.0f} steps/h")
            print(f"  ev last6 {ev} | vloss {vl} | entropy {en} | staleness {float(L['staleness_mean']):.2f}")
            print(f"  ops {ops} | ADD+INSERT={ops['ADD_CALL']+ops['INSERT']:.2f}")
            print(f"  ETA {var}: {time.strftime('%H:%M', time.localtime(time.time()+eta_var))} | ALL: {time.strftime('%m/%d %H:%M', time.localtime(time.time()+eta_all))}")
        else:
            print(f"[{var}] train_log empty")
    else:
        print(f"[{var}] no train_log yet")
    eps = []
    for f in glob.glob(f"{R}/work/rl/episodes_*.jsonl"):
        eps += [json.loads(l) for l in open(f) if l.strip()]
    if eps:
        eps.sort(key=lambda e: e['t'])
        n = len(eps); k = max(1, n // 10)
        def m(key, w): return np.abs([x for e in w for x in e.get(key, [])]).mean() if w else 0
        le = [e['len_end'] for e in eps]
        l0 = [e['len0'] for e in eps]
        print(f"  seed len0 last10% {np.mean(l0[-k:]):.1f} | REMOVE-driven shrink check")
        print(f"  episodes {n}: len first10% {np.mean(le[:k]):.1f} -> last10% {np.mean(le[-k:]):.1f} | recent |r| cov={m('rc',eps[-k:]):.4f} rare={m('rr',eps[-k:]):.4f} shape={m('rs',eps[-k:]):.4f}")
    for f in ("stdout.log", "learner.log"):
        p = f"{R}/{f}"
        if os.path.exists(p):
            bad = [l.strip()[:140] for l in open(p, errors="ignore") if re.search(r"Traceback|QemuIOException|Failed to launch|Aborting", l)]
            print(f"  {f}: {len(bad)} error lines" + (f" last: {bad[-1]}" if bad else ""))
d = subprocess.run("sudo dmesg | grep -cE 'ToPA|BUG|Oops'", shell=True, capture_output=True, text=True).stdout.strip()
mem = subprocess.run("free -g | awk 'NR==2{print $7}'", shell=True, capture_output=True, text=True).stdout.strip()
disk = subprocess.run("df -h /home | awk 'NR==2{print $4}'", shell=True, capture_output=True, text=True).stdout.strip()
print(f"host: dmesg ToPA/BUG/Oops={d} mem_avail={mem}G disk_avail={disk}")
