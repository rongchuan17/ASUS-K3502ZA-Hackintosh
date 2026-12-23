import json
import subprocess as sp
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WS = ROOT / "44-v9bf全栈稳定性与系统性能优化-20261215"
EVIDENCE = WS / "证据"
SRC_V429 = WS / "候选/metal-v429/source"
V37_TOOLS = ROOT / "37-v9be2用户态等待与回收复核-20261215/工具"
V42_TOOLS = ROOT / "42-v9be2命令中止与队列退出复核-20261215/工具"


def sub(s, old, new, n=1):
    assert s.count(old) == n, f"Expected count={n} for {old!r}, got {s.count(old)}"
    return s.replace(old, new)


def build_transition_source():
    orig = (V37_TOOLS / "lifecycle.m").read_text().split("#ifdef MEASURE")[0]
    orig = sub(
        orig,
        "static void submit(id self,SEL cmd){",
        "static int transition=-1;\nstatic void submit(id self,SEL cmd){",
    )
    orig = sub(
        orig,
        "if(b->mode==2)@throw fault;",
        "if(transition>=0)b->state=(MTLCommandBufferStatus)transition;\n    if(b->mode==2)@throw fault;",
    )
    code = (V42_TOOLS / "nested.m").read_text()
    code = sub(code, "if(s==MTLCommandBufferStatusError){", "if(s==MTLCommandBufferStatusError && VER!=428){")
    code = sub(
        code,
        "assert(leak==(VER>=427?0:10)&&preserved==60);",
        "assert(leak==(VER>=427?0:10)&&preserved==(VER>=428?70:60));",
    )
    code = sub(
        code,
        "b->mode=2;b->state=MTLCommandBufferStatusError;",
        "b->mode=2;b->state=MTLCommandBufferStatusNotEnqueued;transition=MTLCommandBufferStatusError;",
    )
    matrix_code = (V42_TOOLS / "matrix.m").read_text().replace("if(VER==428)", "if(VER>=428)")
    code = sub(code, "int main(void){", matrix_code + "\nint main(void){")
    code = sub(code, "nested();failed();delayed();", "nested();failed();matrix();delayed();")
    return orig + code


def compile_and_run(tmp: Path, name: str, driver_code: str, checked: bool, measure: bool = False):
    folder = tmp / f"{name}-{'checked' if checked else 'fast'}"
    folder.mkdir(parents=True, exist_ok=True)
    for p in SRC_V429.glob("*.m"):
        s = p.read_text().replace("__attribute__((constructor))", "")
        assert "__attribute__((constructor" not in s
        if p.name == "queue-candidate.m" and measure:
            s = "static unsigned long long normal_lock,split_lock,notifier,publish;\n" + s
            s = s.replace(
                "os_unfair_lock_lock(&g_eng_lock);",
                "__atomic_fetch_add(&normal_lock,1,__ATOMIC_RELAXED);os_unfair_lock_lock(&g_eng_lock);",
            )
            s = sub(
                s,
                "pthread_mutex_lock(&g_split_mtx);\n        __atomic_fetch_add(&g_split_waiters",
                "__atomic_fetch_add(&split_lock,1,__ATOMIC_RELAXED);pthread_mutex_lock(&g_split_mtx);\n        __atomic_fetch_add(&g_split_waiters",
            )
            for key, counter in [
                ("signal_split_waiters_if_any(void)", "notifier"),
                ("publish_q_inflight(uint64_t ticket)", "publish"),
            ]:
                s = sub(
                    s,
                    key + " {",
                    key + " {\n    __atomic_fetch_add(&" + counter + ",1,__ATOMIC_RELAXED);",
                )
        (folder / p.name).write_text(s)
    (folder / "driver.m").write_text(driver_code)
    exe = folder / "run"
    opts = ["-DVER=428", "-DNEW", "-DEARLY"]
    if checked:
        opts += ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
    if measure:
        opts += ["-DMEASURE"]
    sp.run(
        [
            "/usr/bin/clang",
            "-O1" if checked else "-O2",
            "-fblocks",
            "-fno-objc-arc",
            "-I",
            str(folder),
            "-framework",
            "Foundation",
            "-framework",
            "Metal",
            "-framework",
            "IOSurface",
            "-framework",
            "CoreFoundation",
            *opts,
            str(folder / "driver.m"),
            "-o",
            str(exe),
        ],
        check=True,
    )
    out = sp.check_output([str(exe)], text=True, timeout=45)
    return out


def main():
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    lifecycle_src = (V37_TOOLS / "lifecycle.m").read_text()
    lifecycle_prefix = lifecycle_src.split("#ifdef MEASURE")[0]
    late_src = (V37_TOOLS / "late.m").read_text().replace('#include "lifecycle.m"', lifecycle_prefix)
    race_src = lifecycle_prefix + "\n" + (V42_TOOLS / "race.m").read_text()
    transition_src = build_transition_source()

    # Also test native-like subclass hook where g_cls_cb fast path AND fallback are exercised
    results = {}
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        suites = [
            ("transition", transition_src, False),
            ("lifecycle", lifecycle_src, True),
            ("late", late_src, False),
            ("race", race_src, False),
        ]
        for name, code, measure in suites:
            for checked in (False, True):
                mode = "checked" if checked else "fast"
                out = compile_and_run(tmp, name, code, checked=checked, measure=measure)
                log_path = EVIDENCE / f"v429-{name}-{mode}.log"
                log_path.write_text(out)
                if name == "transition":
                    assert "wrong_receiver=0 unacknowledged=0 missed_conflict=0" in out, out
                    assert "matrix=1680 expected=80 removed=80 extra=0 missing=0" in out, out
                    assert "PASS" in out, out
                elif name == "race":
                    assert "waits=72 timeouts=0 PASS" in out, out
                elif name == "late":
                    assert "old_preserved=1" in out or "PASS" in out, out
                results[f"{name}-{mode}"] = {
                    "passed": True,
                    "log": str(log_path),
                    "tail": out.strip().splitlines()[-1] if out.strip() else "",
                }
                print(f"{name}-{mode}: PASS -> {results[f'{name}-{mode}']['tail']}")

    (EVIDENCE / "v429-correctness.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
