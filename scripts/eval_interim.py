#!/usr/bin/env python3
"""Interim eval comparison: per arm final edges @3h and AUC(edges vs time, 0..3h), completed runs only."""
import glob, os, numpy as np, time
E = "/home/hyunjung/work/Winkernel_RL/runs/eval"
H = 3 * 3600
def load(p):
    t, e, x = [], [], []
    for l in open(p):
        if l.startswith("#"): continue
        v = l.strip().split(";")
        if len(v) < 13: continue
        t.append(float(v[0])); e.append(float(v[12])); x.append(float(v[11]))
    return np.array(t), np.array(e), np.array(x)
def metrics(p):
    t, e, x = load(p)
    m = t <= H
    t, e, x = t[m], e[m], x[m]
    grid = np.linspace(0, H, 1081)
    eg = np.interp(grid, t, e, left=0)
    auc = np.trapezoid(eg, grid) / H          # time-averaged edges
    return e[-1], auc, x[-1] / max(t[-1], 1), t[-1]
out = ["# 평가 중간 비교 (자동 생성 %s)" % time.strftime("%m/%d %H:%M"), "",
       "완료 run만 포함. 결론 아님 — 시드 수가 적음. AUC = 0~3h 전역 edge의 시간 평균.", ""]
for split in ("main", "heldout"):
    rows = []
    for arm_dir in sorted(glob.glob(f"{E}/{split}/*")):
        arm = os.path.basename(arm_dir); vals = []
        for sd in sorted(glob.glob(f"{arm_dir}/seed[0-9]")):
            if os.path.exists(f"{sd}/DONE") and os.path.exists(f"{sd}/work/stats.csv"):
                vals.append((os.path.basename(sd),) + metrics(f"{sd}/work/stats.csv"))
        if vals: rows.append((arm, vals))
    if not rows: continue
    out += [f"## {split}", "", "| arm | n시드 | 최종 edge (평균) | AUC (평균) | execs/s | 시드별 최종 edge |", "|---|---|---|---|---|---|"]
    for arm, vals in rows:
        fe = [v[1] for v in vals]; au = [v[2] for v in vals]; xs = [v[3] for v in vals]
        out.append(f"| {arm} | {len(vals)} | {np.mean(fe):,.0f} | {np.mean(au):,.0f} | {np.mean(xs):.1f} | " + ", ".join(f"{v[0]}:{v[1]:,.0f}" for v in vals) + " |")
    out.append("")
open("/home/hyunjung/work/Winkernel_RL/results/eval/interim.md", "w").write("\n".join(out) + "\n")
print("\n".join(out))
