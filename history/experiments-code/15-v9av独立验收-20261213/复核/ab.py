import json, os, re, statistics as st, subprocess as sp, time
from pathlib import Path

root = Path("/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122")
cand = root / "07-增量诊断/20261213-v9au-四轮审计系统性修复候选"
import sys
tests = Path(sys.argv[1])
ev = Path(__file__).resolve().parents[1] / "证据"
v412 = "/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib"

base_env = dict(os.environ)
for k in list(base_env):
    if k.startswith(("V9","DYLD_")):
        del base_env[k]
base_env["V9MTL_STATS_PATH"] = v412

rows = []
for i, pace in enumerate([0, 1, 1, 0, 0, 1, 0, 1]):
    env = dict(base_env)
    if not pace:
        env["V9MTL_MQ_PACE"] = "0"
    start = time.monotonic()
    worker = sp.Popen([tests / "suite", "--worker", "12"], env=env, text=True, stdout=sp.PIPE, stderr=sp.STDOUT)
    try:
        main = sp.run([tests / "pace"], env=env, text=True, stdout=sp.PIPE, stderr=sp.STDOUT, timeout=25)
        w = worker.communicate(timeout=20)[0]
    finally:
        if worker.poll() is None:
            worker.terminate()
            worker.wait()
    elapsed = time.monotonic() - start
    assert main.returncode == 0 and worker.returncode == 0, f"rc main={main.returncode} worker={worker.returncode}\n{main.stdout}\n{w}"
    (ev / ("pace-%d.txt"%i)).write_text(main.stdout+"\n"+w)
    lines = main.stdout.splitlines()
    vals = {k: float(v) for line in lines if line.startswith(("PART2", "V49", "V411")) for k, v in re.findall(r"(\w+)=([.0-9]+)", line)}
    vals.update(pace=pace, worker=int(re.search(r"frames=(\d+)", w)[1]), duration=round(elapsed, 3))
    vals["over_pct"] = round(100.0 * vals["over16ms"] / vals["fg_frames"], 3)
    vals["sum"] = vals["total_submits"] + vals["worker"]
    waits = sorted(float(l.split(",")[5]) - float(l.split(",")[4]) for l in lines if l.startswith("F,"))
    vals["wait_p99"] = round(waits[int(0.99 * vals["fg_frames"])], 3) if waits else 0.0
    vals["heavy"] = vals["worker"] + (vals["total_submits"] - vals["fg_frames"]) / 3.0
    print(f"LONG[{i}]", vals, flush=True)
    rows.append(vals)
    time.sleep(1)

med_long = {str(v): {k: st.median(r[k] for r in rows if r["pace"] == v) for k in rows[0]} for v in (0, 1)}
(ev / "ab-12s-v412.json").write_text(json.dumps(dict(rows=rows, medians=med_long), indent=2))
print("LONG_MEDIANS:", json.dumps(med_long, indent=2), flush=True)

fix = []
for i, mode in enumerate([1, 0, 0, 1, 1, 0, 1, 0]):
    env = dict(base_env)
    if not mode:
        env["V9MTL_MQ_PACE"] = "0"
    line = sp.check_output([tests / "fixed", "350"], env=env, text=True, timeout=45).strip()
    print(f"FIXED[{i}] mode={mode} {line}", flush=True)
    vals = {k: float(v) for k, v in re.findall(r"(\w+)=([.0-9]+)", line)}
    assert vals["bg_draws"] == 7350 and vals["errors"] == 0, line
    vals.update(pace=mode, mixed_per_s=1000.0 * (7350.0 + vals["fg_frames"]) / vals["elapsed_ms"], bg_per_s=7350000.0 / vals["elapsed_ms"])
    fix.append(vals)
    time.sleep(1)

med_fix = {str(v): {k: st.median(r[k] for r in fix if r["pace"] == v) for k in fix[0]} for v in (0, 1)}
(ev / "ab-fixed-v412.json").write_text(json.dumps(dict(rows=fix, medians=med_fix), indent=2))
print("FIXED_MEDIANS:", json.dumps(med_fix, indent=2), flush=True)
