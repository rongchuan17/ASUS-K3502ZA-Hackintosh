import itertools
import json
import statistics
import subprocess as sp
import tempfile
from pathlib import Path

WS = Path(__file__).resolve().parents[1]
ROOT = WS.parent
V37_TOOLS = ROOT / "37-v9be2用户态等待与回收复核-20261215/工具"

VERSIONS = {
    "v4.17": next((ROOT / "07-增量诊断").glob("20261214-v9bb-审计19*/userland-v9mtlinitfix-v417")) / "source",
    "v4.26": next(ROOT.glob("37-v9be2用户态*/候选/metal-v426/source")),
    "v4.28": ROOT / "42-v9be2命令中止与队列退出复核-20261215/候选/metal-v428/source",
    "v4.29": WS / "候选/metal-v429/source",
    "v4.30": WS / "候选/metal-v430/source",
}


def compile_speed(tmp: Path, tag: str, src_dir: Path, n_iters: int = 16384):
    folder = tmp / f"speed-{tag}"
    folder.mkdir()
    for p in src_dir.glob("*.m"):
        s = p.read_text().replace("__attribute__((constructor))", "")
        (folder / p.name).write_text(s)
    drv = (V37_TOOLS / "speed.m").read_text().replace('#include "lifecycle.m"', (V37_TOOLS / "lifecycle.m").read_text())
    drv = drv.replace("mark(b,R,0,0,0);", "b->state=MTLCommandBufferStatusNotEnqueued;mark(b,R,0,0,0);")
    drv = drv.replace("#define N 8192", f"#define N {n_iters}")
    ver_num = tag.replace("v", "").replace(".", "")
    (folder / "speed.m").write_text(drv)
    exe = folder / "run"
    opts = [f"-DVER={ver_num}"]
    if ver_num == "417":
        opts.append("-DLEGACY")
    else:
        opts += ["-DNEW", "-DEARLY"]
    sp.run(
        [
            "/usr/bin/clang", "-O2", "-fblocks", "-fno-objc-arc", "-I", str(folder),
            "-framework", "Foundation", "-framework", "Metal", "-framework", "IOSurface",
            "-framework", "CoreFoundation", *opts, str(folder / "speed.m"), "-o", str(exe),
        ],
        check=True,
    )
    return exe


def main():
    rows = []
    with tempfile.TemporaryDirectory() as td:
        exes = {v: compile_speed(Path(td), v, sdir) for v, sdir in VERSIONS.items()}
        procs = {v: sp.Popen([str(exe)], stdin=sp.PIPE, stdout=sp.PIPE, text=True) for v, exe in exes.items()}
        try:
            for v in procs:
                print(2, file=procs[v].stdin, flush=True)
                procs[v].stdout.readline()
            orders = list(itertools.permutations(["v4.26", "v4.28", "v4.29", "v4.30", "v4.17"]))[:6]
            for rep, order in enumerate(orders):
                for nthreads in (1, 2, 4):
                    for v in order:
                        print(nthreads, file=procs[v].stdin, flush=True)
                        parts = procs[v].stdout.readline().strip().split(",")
                        rows.append({
                            "version": v,
                            "threads": nthreads,
                            "rep": rep,
                            "count": int(parts[2]),
                            "wall_ns": float(parts[3]),
                            "cpu_ns": float(parts[4]),
                            "p50_ns": int(parts[5]),
                            "p99_ns": int(parts[6]),
                        })
        finally:
            for p in procs.values():
                p.stdin.close()
            for p in procs.values():
                assert p.wait(timeout=10) == 0

    summary = {}
    for n in (1, 2, 4):
        summary[str(n)] = {}
        for v in ("v4.17", "v4.26", "v4.28", "v4.29", "v4.30"):
            sel = [r for r in rows if r["threads"] == n and r["version"] == v]
            summary[str(n)][v] = {
                "wall_ns_med": round(statistics.median([r["wall_ns"] for r in sel]), 2),
                "cpu_ns_med": round(statistics.median([r["cpu_ns"] for r in sel]), 2),
                "p50_ns_med": round(statistics.median([r["p50_ns"] for r in sel]), 2),
                "p99_ns_med": round(statistics.median([r["p99_ns"] for r in sel]), 2),
            }
    out_obj = {"summary_median": summary, "rows": rows}
    (WS / "证据/metal-cpu-hook-microbench-v430.json").write_text(json.dumps(out_obj, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
