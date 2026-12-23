#!/usr/bin/env python3
"""Run all kernel unit, boundary, wrapper, and hardware-model replay tests
directly against 221/候选/kernel-v25/source in both -O2 and ASan+UBSan."""
from pathlib import Path
import subprocess as sp
import tempfile
import sys

WS = Path("/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122")
V25 = WS / "221-v25去噪日用版与全量收益整合-20261217"
SRC = V25 / "候选/kernel-v25/source"
D46 = WS / "46-v430日用修正与v9bf3验证-20261215"
D65 = WS / "65-BCS5冻结追踪与复核-20261216"
D79 = WS / "79-首次提交与排队分离-20261216"
D82 = WS / "82-CTX2上下文页刷新-20261216"

MODES = [
    ("O2", ["-O2"]),
    ("ASAN_UBSAN", ["-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]),
]

def run_cmd(argv, stdin_data=None):
    p = sp.run(argv, input=stdin_data, capture_output=True, text=True)
    if p.returncode != 0:
        print("FAIL:", " ".join(map(str, argv)), file=sys.stderr)
        print(p.stdout, file=sys.stderr)
        print(p.stderr, file=sys.stderr)
        sys.exit(1)
    return p.stdout.strip()

def main():
    logs = []
    with tempfile.TemporaryDirectory() as td_str:
        td = Path(td_str)

        # 1 & 2: v9bf3 test_v9bf.cpp + edges.cpp
        for name in ["test_v9bf.cpp", "edges.cpp"]:
            cpp = D46 / "工具" / name
            for label, flags in MODES:
                out = td / f"{name}_{label}"
                run_cmd(["clang++", "-std=c++17", *flags, "-I", str(SRC), str(cpp), "-o", str(out)])
                res = run_cmd([str(out)])
                line = f"[PASS] {name} ({label}): {res.splitlines()[-1] if res else 'ok'}"
                print(line)
                logs.append(line)

        # 3: v9bf3 rescueAfterNative extracted from v25 source
        s_ui = (SRC / "ASUSUiTimeoutDiag.hpp").read_text()
        t_v9 = (D46 / "工具/test_v9bf.cpp").read_text()
        rescue_src = (
            '#include <cassert>\n#include <cstdio>\n#include <cstring>\n#include "ASUSStrandedChannelDiag.hpp"\n'
            + t_v9[t_v9.index("struct FakeStamp"):t_v9.index("void testStrandedChannelDiag()")]
            + """
using Stamp=FakeStamp;
static Stamp simulated{};
static uint64_t schedulerVtable;
static unsigned called;
static bool finishNow;
template<class T> static bool read(uint64_t addr,uint64_t off,T &out){
    if(!addr)return false;
    std::memcpy(&out,(const void*)(addr+off),sizeof(out));
    return true;
}
static void stamp(Stamp &out,void *,uint32_t){out=simulated;}
static bool native(uint64_t scheduler,uint32_t engine){
    assert(scheduler==simulated.scheduler && engine==1); ++called;
    if(finishNow)simulated.returned=simulated.submitted;
    return true;
}
"""
            + s_ui[s_ui.index("static ASUSStrandedChannelDiag::State"):s_ui.index("static mach_vm_address_t originalTimeout")]
            + s_ui[s_ui.index("static void rescueAfterNative"):s_ui.index("static void *timeout(")]
            + "\nint main(){\n"
            + t_v9[t_v9.index("    FakeKernelMem mem{};"):t_v9.index("    auto reader = []")]
            + """
    schedulerVtable=vt;
    mem.cs[0x1c3c]=1;
    uint64_t &item=*reinterpret_cast<uint64_t*>(mem.cs+0x1400+28*32);
    item=0x1234;
    simulated=st;
    auto run=[&](){rescueAfterNative(mem.machine,28,st,st,nullptr);};
    run();assert(rescueNoNotify==1&&!strandedDiag.satisfiedWaitWakeCount);
    notifyEngineFn=native;
    simulated.submitted++;
    run();assert(rescueChanged==1 && !called);
    simulated=st;
    run();assert(called==1 && !rescueAdvanced && strandedDiag.satisfiedWaitWakeCount==1);
    run();assert(called==1);
    st.time+=6000000000ULL;simulated=st;
    finishNow=true;
    run();assert(called==2 && rescueAdvanced==1);
    st.time+=6000000000ULL;simulated=st;
    mem.peerChannelStamp[0]=498;
    *reinterpret_cast<uint64_t*>(mem.cs+0x240)=1ULL<<28;
    *reinterpret_cast<uint64_t*>(mem.chanRing+0x4048)=5;
    run();assert(called==2);
    *reinterpret_cast<uint64_t*>(mem.cs+0x240)=0;
    *reinterpret_cast<uint64_t*>(mem.cs+0x3c0)=0;
    run();assert(rescueNoMask==1 && called==2);
    printf("PASS notified=%u immediate_done=%u no_mask=%u changed=%u no_notify=%u\\n",called,rescueAdvanced,rescueNoMask,rescueChanged,rescueNoNotify);
}
"""
        )
        rescue_cpp = td / "rescue_v25.cpp"
        rescue_cpp.write_text(rescue_src)
        for label, flags in MODES:
            out = td / f"rescue_{label}"
            run_cmd(["clang++", "-std=c++17", *flags, "-I", str(SRC), str(rescue_cpp), "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] rescueAfterNative ({label}): {res}"
            print(line)
            logs.append(line)

        # 4: BCS5 replay.cpp (46/test_v9bf.cpp already supersedes 65/regress.cpp)
        events_txt = (D65 / "证据/events").read_text()
        for name in ["replay.cpp"]:
            cpp = D65 / "工具" / name
            for label, flags in MODES:
                out = td / f"bcs5_{name}_{label}"
                run_cmd(["clang++", "-std=c++17", *flags, "-I", str(SRC), str(cpp), "-o", str(out)])
                res = run_cmd([str(out)], stdin_data=events_txt)
                line = f"[PASS] bcs5/{name} ({label}): {res}"
                print(line)
                logs.append(line)

        # 5: BCS5 wrapper extracted directly from v25 kern_gen11.cpp
        full_k = (SRC / "kern_gen11.cpp").read_text()
        hook = full_k[full_k.index("static uint64_t xeCsbDetail(void *that, uint32_t *out"):]
        hook = hook[:hook.index("    auto *traceDesc=")] + "    return r;\n}\n"
        assert hook.count("FunctionCast(") == 1
        stub = full_k[full_k.index("static void asusWakeSourceEvent("):full_k.index("static void asusBcsSubmitEvent(")]
        wrap_src = (D65 / "工具/wrapper.in").read_text().replace("/*HOOK*/", hook).replace("/*EVENT*/", stub)
        wrap_src = wrap_src.replace('"证据/mock-global.bin"', f'"{td}/mock-global.bin"').replace('"证据/mock-recent.bin"', f'"{td}/mock-recent.bin"')
        wrap_cpp = td / "bcs5_wrapper_v25.cpp"
        wrap_cpp.write_text(wrap_src)
        for label, flags in MODES:
            out = td / f"bcs5_wrapper_{label}"
            run_cmd(["clang++", "-std=c++17", *flags, "-I", str(SRC), str(wrap_cpp), "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] bcs5/wrapper ({label}): {res}"
            print(line)
            logs.append(line)

        # 6: CTX2 page test against v25 AsusCtx2.hpp
        ctx2_test = (D82 / "test.cpp").read_text().replace('#include "page.hpp"', '#include "AsusCtx2.hpp"')
        ctx2_cpp = td / "ctx2_test_v25.cpp"
        ctx2_cpp.write_text(ctx2_test)
        for label, flags in MODES:
            out = td / f"ctx2_test_{label}"
            run_cmd(["clang++", "-std=c++17", *flags, "-I", str(SRC), str(ctx2_cpp), "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] ctx2/test ({label}): {res}"
            print(line)
            logs.append(line)

        # 7: CTX2 65536 paired Init+Slot replay comparing 79 CTX1 vs v25 kern_gen11.cpp
        a_src = (D79 / "候选/ctx/source/kern_gen11.cpp").read_text()
        b_src = full_k
        m = (D79 / "model.cpp").read_text().split('#include "versions.h"')[0]
        m = m.replace("[128]", "[1024]").replace("struct Dev{", """#include "AsusCtx2.hpp"
struct Dev{
 uint32_t cpu[1024]{},other[1024]{};
 uint64_t dirty=0;
 void writeback(unsigned line){
  if(dirty&(1ULL<<line)){
   memcpy(pages[1]+line*16,cpu+line*16,64);
   dirty &= ~(1ULL<<line);
  }
 }
 void all(){for(unsigned i=0;i<64;i++)writeback(i);++flush;}
""")
        m += a_src[a_src.index("struct AsusCtxPhase"):a_src.index("// V509: Hook IGHardwareContext::initWithOptions")]
        m += """
static uint64_t ctx2Stats[AsusCtx2::Count];
static AsusCtx2::Result tryCtx2(Dev *d,uint32_t idx,uint64_t &expected){
 expected=0x2200000003ULL; if(d->flags&16)expected^=4096;
 constexpr uint64_t va=0xffffff8000050000ULL;
 return AsusCtx2::attempt(va,idx,[d](uint64_t){return d->flags&8?0u:0x2200000u;},
 [d](uint32_t i){return uint64_t(d->readReg32(GGTT_PTE_HI(i)))<<32|d->readReg32(GGTT_PTE_LO(i));},
 [d](uint64_t){return d->dirty&1?d->cpu[1]:d->pages[1][1];},
 [d](uint64_t){for(unsigned i=0;i<4096;i+=64)d->writeback(i/64);});
}
"""
        for name_prefix, src_text in [("A", a_src), ("B", b_src)]:
            for tag, fn in [("Init", "IGHardwareContextinitWithOptions"), ("Slot", "IGHardwareContextwithOptions")]:
                i = src_text.index("uint32_t lrcaGpuVa =", src_text.index("Gen11::" + fn + "("))
                t = src_text[src_text.index("\n", i):src_text.index("\n}", i)].replace("return ret;", "return;").replace("return ctx;", "return;")
                t = t.replace('asm volatile("wbinvd" ::: "memory");', "cb->all();").replace('asm volatile("sfence" ::: "memory");', "++cb->fence;")
                assert "asm " not in t and "cb->all()" in t
                m += "void " + name_prefix + tag + "(Dev*cb){auto *that=cb;uint32_t lrcaGpuVa=0x40000;" + t + "\n}\n"
        m += """
static uint32_t r=821;
uint32_t rand32(){return r=r*1664525u+1013904223u;}
int main(){
 const uint32_t h[]={0x11081019,0xffffff,0x11001005,0,0xbfbfbf,0x11001003,0x11000005,~0u};
 unsigned saved=0;
 for(unsigned t=0;t<65536;t++){
  Dev x;x.flags=t%16+((t>>14)&1)*16;
  for(unsigned j=0;j<1024;j++){
   x.cpu[j]=rand32();x.pages[1][j]=rand32();x.pages[2][j]=rand32();
  }
  x.pages[1][1]=h[(t>>4)&7];x.cpu[1]=h[(t>>7)&7];x.pages[2][1]=h[(t>>10)&7];
  x.dirty=(uint64_t(rand32())<<32)|(rand32()&~1U)|((t>>13)&1U);
  Dev y=x;y.aperturePtr=y.temp;
  AInit(&x);BInit(&y);
  auto check=[&]{
    assert(!x.current&&!y.current&&x.dirty==y.dirty);
    assert(!memcmp(x.pages,y.pages,sizeof(x.pages)));
    assert(x.fence==y.fence && x.writes==y.writes);
  };
  assert(!x.dirty && !y.dirty);check();saved+=x.flush-y.flush;
  x.cpu[1]=y.cpu[1]=h[rand32()>>29];
  x.dirty=y.dirty=t&1;
  ASlot(&x);BSlot(&y);check();
 }
 assert(ctx2Stats[AsusCtx2::Changed]==3072);assert(saved==3072 && saved==ctx2Stats[AsusCtx2::Target]);
 printf("65536 paired init+slot runs PASS; targeted=%u full=%u\\n",saved,65536-saved);
}
"""
        replay_cpp = td / "ctx2_replay_v25.cpp"
        replay_cpp.write_text(m)
        for label, flags in MODES:
            out = td / f"ctx2_replay_{label}"
            run_cmd(["clang++", "-std=c++17", *flags, "-I", str(SRC), str(replay_cpp), "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] ctx2/replay ({label}): {res}"
            print(line)
            logs.append(line)

    (V25 / "证据/kernel-v25-tests.log").write_text("\n".join(logs) + "\n")
    print(f"ALL {len(logs)} KERNEL TEST RUNS PASSED.")

if __name__ == "__main__":
    main()
