"""Use in-memory, side-effect-free test doubles for the stop hook. No physical or device reads."""
from pathlib import Path
import tempfile,subprocess
d=Path(__file__).resolve().parent
k,=d.parent.glob('246-*/kernel/source')
def part(f,a,b): return ''.join((k/f).read_text().splitlines(True)[a-1:b])
defs=''.join(part('kern_gen11.hpp',n,n) for n in (194,217,218,321,322,324,325,326,349,350,360,366,368,379,380,381,385,387))
stop=part('kern_gen11.cpp',12861,12978)
code=r"""
#include <cstdio>
#include <cassert>
#include <cstdint>
#define SYSLOG(...) ((void)0)
#define FunctionCast(fn,org) (org)
static unsigned resets,stops,ctlWrites,ctlValue,polls,diagCalls;
static uint32_t head,tail,execLow,ctl;
static bool missing,stuck;
static void xeFwGraceFlush(void*){}
static void applyPreStopEngineWorkarounds(int){}
static uint32_t IOMappedRead32(uint64_t){diagCalls++;return 0;}
""" +defs+r"""
struct Sim {
    bool isRealTGL=false;
    unsigned long ostopGraphicsEngine(void*){stops++;return 1;}
    uint32_t readReg32(uint32_t reg){
        if(reg==GEN6_GDRST){polls++;return stuck?GEN6_GRDOM_RENDER:0;}
        if(missing)return UINT32_MAX;
        switch(reg) {
            case RING_HEAD(RENDER_RING_BASE): return head;
            case RING_TAIL(RENDER_RING_BASE): return tail;
            case RING_CTL(RENDER_RING_BASE): return ctl;
            case RING_EXECLIST_STATUS(RENDER_RING_BASE): return execLow;
            default:return 0;
        }
    }
    void writeReg32(uint32_t reg,uint32_t val){
        if(reg==GEN6_GDRST && val==GEN6_GRDOM_RENDER)resets++;
        if(reg==RING_CTL(RENDER_RING_BASE)){ctlWrites++;ctlValue=val;}
    }
} sim;
namespace NGreen {Sim *callback=&sim;}
static Sim *callback=&sim;
namespace Gen11{unsigned long stopGraphicsEngine(void*);}
""" +stop+r"""
void run(const char *label,uint32_t status,uint32_t current,bool equal,bool bad,bool hang,int expect,uint32_t expectedCtl){
    resets=ctlWrites=ctlValue=polls=stops=diagCalls=0;
    execLow=status;ctl=current;missing=bad;stuck=hang;
    head=0;tail=equal?0:128;
    Gen11::stopGraphicsEngine(&sim);
    printf("%s exec=%08x equal=%d currentCtl=%08x reset=%u polls=%u orig=%u ctlWrites=%u postCTL=%08x diagnostic_calls=%u\n",
        label,status,equal,current,resets,polls,stops,ctlWrites,ctlValue,diagCalls);
    assert(resets==expect && stops==1 && ctlValue==expectedCtl);
    assert(polls==(hang?1000:expect));
}
int main(){
    run("different",1,0x1001,false,false,false,0,0x1001);
    run("idle_pattern",1,0x1001,true,false,false,1,0x1001);
    run("next_zero",0,0,true,false,false,0,0x1001);
    run("busy_pattern",0x18098,0x1001,true,false,false,0,0x1001);
    run("timeout",1,0x1001,true,false,true,1,0x1001);
    run("unavailable",UINT32_MAX,UINT32_MAX,true,true,true,1,UINT32_MAX);
    assert(diagCalls==32);
    run("zero_after_bad",0,0,true,false,false,0,UINT32_MAX);
    for(int i=0;i<5;i++)run("repeat_idle",1,0x1001,true,false,false,1,0x1001);
    run("budget_spent",1,0x1001,true,false,false,0,0x1001);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    f=Path(tmp)/'stop.cpp';f.write_text(code)
    for opts in (['-O2'],['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all']):
        print(*opts,flush=True)
        subprocess.run(['clang++','-std=c++17',*opts,f,'-o',f.with_suffix('')],check=True)
        subprocess.run([f.with_suffix('')],timeout=10,check=True)
