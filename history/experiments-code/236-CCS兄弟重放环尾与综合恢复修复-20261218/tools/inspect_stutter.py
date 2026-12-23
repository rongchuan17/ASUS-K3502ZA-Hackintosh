#!/usr/bin/env python3
"""Read-only inspection of binary IORegistry diag blobs, .gpuRestart header, and live stutter telemetry."""
from pathlib import Path
import json, plistlib, re, struct, subprocess as sp, sys, time

CCS5_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CCS5_DIR / "tools"))
from decode import decode as decode_gpr1

OUT = sorted((CCS5_DIR / "acceptance").iterdir())[-1]

# 1. Grab binary diagnostic properties directly via ioreg -l -a -d 1 (root node) and -c IntelAccelerator
root_xml = sp.check_output(["/usr/sbin/ioreg", "-r", "-c", "IORegistryEntry", "-d", "1", "-a"], timeout=20)
def find_blobs(obj, out_map):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, (bytes, bytearray)) and k.startswith("asus-"):
                out_map[k] = bytes(v)
            elif isinstance(v, (dict, list)):
                find_blobs(v, out_map)
    elif isinstance(obj, list):
        for x in obj:
            find_blobs(x, out_map)

blobs = {}
find_blobs(plistlib.loads(root_xml), blobs)
if "asus-gpu-reset-diag-v1" not in blobs:
    # Fallback: dump full root properties with ioreg -d 1 -l -a
    full_xml = sp.check_output(["/usr/sbin/ioreg", "-d", "1", "-l", "-a"], timeout=20)
    find_blobs(plistlib.loads(full_xml), blobs)

print("=== Binary Blobs Found ===", sorted(blobs.keys()))
for name, b in sorted(blobs.items()):
    (OUT / f"{name}.bin").write_bytes(b)
    if name == "asus-gpu-reset-diag-v1":
        magic, ver, cap, nxt, rsize = struct.unpack_from("<5I", b, 0)
        print(f"GPR1: next={nxt} size={len(b)}")
        for row in decode_gpr1(b):
            print("  GPR1 decoded:", json.dumps(row))
        # Also dump full non-pointer fields of record 0
        if nxt >= 1:
            off = 32
            begin, own, sib, flags, did, exDid, snapHws, sibHws, rcuAfter = struct.unpack_from("<9I", b, off)
            t0, t1 = struct.unpack_from("<2Q", b, off + 40)
            end, pad = struct.unpack_from("<2I", b, off + 376)
            res = struct.unpack_from("<I", b, off + 36)[0]
            print(f"  GPR1 raw[0]: own={own} sib={sib} flags=0x{flags:08x} did=0x{did:x}({did}) exDid=0x{exDid:x} snapHws=0x{snapHws:x} sibHws=0x{sibHws:x} rcuAfter=0x{rcuAfter:x} ccsReadback={res} dur_us={(t1-t0)/1000:.1f} pad={pad}")
            # Streamer snapshots: ownBefore(56), ownAfterOrig(120), sibBefore(184), sibAfterOrig(248), sibAfterReplay(312)
            # Check Stream struct layout: valid(u32), currentBank(u32), csbHead(u32), flag1c3c(u32), streamer(u64), slots[4](u64), progress(u64) = 64 bytes
            for sname, soff in [("ownBefore", 56), ("ownAfterOrig", 120), ("sibBefore", 184), ("sibAfterOrig", 248), ("sibAfterReplay", 312)]:
                s_valid, s_bank, s_csb, s_flag = struct.unpack_from("<4I", b, off + soff)
                s_str, s0, s1, s2, s3, s_prog = struct.unpack_from("<6Q", b, off + soff + 16)
                print(f"    {sname}: valid={s_valid} bank={s_bank} csbHead={s_csb} flag1c3c={s_flag} slots=[{int(bool(s0))},{int(bool(s1))},{int(bool(s2))},{int(bool(s3))}] prog={s_prog}")
    elif name == "asus-ui-timeout-diag-v1":
        magic, ver, cap, nxt, rbytes, busy = struct.unpack_from("<6I", b, 0)
        print(f"UI_TIMEOUT: next={nxt} busy={busy} len={len(b)}")
        for j in range(min(8, nxt)):
            off = 32 + 352 * j
            beg, idx = struct.unpack_from("<2I", b, off)
            # before Stamp at off+8 (80 bytes): time(0), flags(8), machine(16), acc(24), sched(32), vt(40), valid(48), count(52), dmin(56), dmax(60), sub(64), ret(68), cached(72), res(76)
            bt, bvalid, bsub, bret, bres = struct.unpack_from("<Q40xI12xII4xI", b, off + 8)
            at, avalid, asub, aret, ares = struct.unpack_from("<Q40xI12xII4xI", b, off + 88)
            res_ptr, acalls, end = struct.unpack_from("<Q2I", b, off + 336)
            print(f"  rec[{j}]: idx={idx} dur_ms={(at-bt)/1e6:.1f} before={bret}/{bsub}(v={bvalid},progCalls={bres}) after={aret}/{asub}(v={avalid},progRet={ares}) activeCalls={acalls} result_nonnull={bool(res_ptr)}")
    elif name == "asus-timeout-stranded-diag-v1":
        magic, ver, cap, nxt, null_to, wait_c, work_c, sat_w, unc_w = struct.unpack_from("<9I", b, 0)
        print(f"STRANDED: next={nxt} null={null_to} wait={wait_c} work={work_c} satWake={sat_w} uncWake={unc_w}")
        # Header is 48 bytes? Let's check record size from (len - header)
        print(f"  stranded total bytes={len(b)}")

# 2. Sample two snapshots of ALL xe-* keys 2 seconds apart to see live activity/rates/WA/freq/ctx1/bcs5
def read_xe():
    raw = sp.check_output(["/usr/sbin/ioreg", "-lw0", "-r", "-c", "IntelAccelerator"], text=True, errors="replace", timeout=20)
    return {k: int(v) for k, v in re.findall(r'"xe-([^"]+)" = (\d+)', raw)}

s1 = read_xe()
time.sleep(2.0)
s2 = read_xe()
print("\n=== Live IntelAccelerator xe-* (2s delta) ===")
for k in sorted(s2):
    d = s2[k] - s1.get(k, 0)
    if d != 0 or any(p in k for p in ("wa-", "gt-", "ctx1-", "ctx2-", "bcs5-", "rec-", "ccs", "rcs", "stranded", "fw-", "perf-", "async", "csb-")):
        print(f"  xe-{k} = {s2[k]}" + (f"  (delta={d:+d}/2s)" if d else ""))

# 3. Check display refresh rate & top CPU consumers & gpuRestart report summary
print("\n=== Top CPU processes ===")
ps = sp.check_output(["/bin/ps", "-Ao", "pid,pcpu,pmem,comm", "-r"], text=True)
print("\n".join(ps.splitlines()[:15]))

print("\n=== Display mode / refresh ===")
sp_disp = sp.check_output(["/usr/sbin/system_profiler", "SPDisplaysDataType"], text=True)
print(sp_disp)

gr = Path("/Library/Logs/DiagnosticReports/Kernel_2026-12-18-102053_123456deMacBook-Pro.gpuRestart")
if gr.exists():
    txt = gr.read_text(errors="replace")
    (OUT / gr.name).write_text(txt)
    print(f"\n=== {gr.name} (first 80 lines) ===")
    print("\n".join(txt.splitlines()[:80]))
