"""Run local control-flow checks with mocks. No MMIO or real GPU submissions."""
from pathlib import Path as P
import tempfile,subprocess,shutil,os
os.chdir(P(__file__).resolve().parents[1])
def one(pattern):return next(P().glob(pattern)).resolve()
k=one('246-*/kernel/source')
def launch(*cmd):subprocess.run(cmd,check=True,timeout=60)
def probe(name,txt,objc=False,flags=[]):
    f=t/(name+('.m' if objc else '.cpp'))
    f.write_text(txt)
    cc=['clang','-fblocks','-fno-objc-arc','-fobjc-weak','-framework','Foundation','-framework','Metal','-framework','IOSurface','-framework','CoreFoundation'] if objc else ['clang++','-std=c++17']
    for mode in [['-O2'],['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all']]:
        print(name,mode,flush=True)
        launch(*cc,*mode,*flags,'-I',k,'-I',t/'tmp',f,'-o',t/name)
        launch(t/name)
with tempfile.TemporaryDirectory(dir='/private/tmp') as tmp:
    t=P(tmp)
    (t/'source').symlink_to(k)
    (t/'tests').mkdir()
    gen=one('237-*/tests/l3mocs.py').read_text().split('# 4. Compile')[0]
    (t/'tests/gen.py').write_text(gen)
    launch('python3',t/'tests/gen.py')
    mock=one('237-*/tests/l3mocs.cpp').read_text().split('static void run() {')[0]
    probe('reset',mock+r"""
}
int main(){
 using namespace ExtractedDriver;
 FakeMmio m;
 gActiveMmio=&m;
 alignas(16) uint8_t acc[0x1200]={};
 uint64_t caps=1ULL<<33;
 memcpy(acc+0x1190,&caps,8);
 volatile uint8_t base=0;
 m.loadAppleHealthyBoot();
 xeRecExSnapshot(acc,&base);
 m.readFailRegs.insert(0x1a4d0);
 xeRecExSnapshot(acc,&base);
 m.readFailRegs.clear();
 m.simulateGdrstRenderWipe();
 auto did=xeRecExFix(acc,&base);
 printf("K1 accepted=%d saved=%08x restored=%08x mask=%x\n",gRecExSnapOk,gRecExGood[2],m.regs[0x1a4d0],did);
 assert(gRecExSnapOk && m.regs[0x1a4d0]==UINT32_MAX);
 m.loadAppleHealthyBoot();
 xeRecExSnapshot(acc,&base);
 m.regs[0xb060]=0;
 xeRecExSnapshot(acc,&base);
 m.simulateGdrstRenderWipe(); xeRecExFix(acc,&base);
 printf("K2 table=%08x saved=%08x restored=%08x mismatches=%u\n",kAppleLncfMocs[16],gRecL3MocsState.b060Pre,m.regs[0xb060],gRecL3MocsState.lastMismatches);
 assert(m.regs[0xb060]==0 && gRecL3MocsState.b060Pre==0);
 m.loadAppleHealthyBoot();xeRecExSnapshot(acc,&base);
 m.simulateGdrstRenderWipe();m.readFailRegs.insert(0xb060);xeRecExFix(acc,&base);
 printf("K2 unreadable post=%08x actual=%08x mismatches=%u\n",gRecL3MocsState.b060Post,m.regs[0xb060],gRecL3MocsState.lastMismatches);
 assert(!gRecL3MocsState.lastMismatches && !m.regs[0xb060]);
}
""")
    w=(k/'kern_green.cpp').read_text().split('static IOReturn wrapWaitForStamp(')[1].split('// V500:')[0]
    probe('boot',r"""
#include "ASUSBootWaitForStampPolicy.hpp"
#include <cassert>
#include <cstdio>
using IOReturn=int;
const int kIOReturnSuccess=0;
namespace Gen11 { bool gGfxAccelStartDone=false; }
static int nativeCalls=0;
int original(void*,int32_t,unsigned,unsigned*){++nativeCalls;return -7;}
#define FunctionCast(a,b) original
#define IOLog(...)
#define SYSLOG(...)
#define FORCEWAKE_RENDER_GEN9 0
#define FORCEWAKE_ACK_RENDER_GEN9 1
#define RING_CTL(x) 2
#define RING_MODE(x) 3
#define RING_HEAD(x) 4
#define RING_TAIL(x) 5
void IOSleep(uint32_t){}
void IODelay(uint32_t){}
bool checkKernelArgument(const char*){return false;}
void publishWfsFastState(const char *s){puts(s);}
struct Mock{
 bool busy=false;
 bool getIsRealTGL(){return false;}
 bool mmioValid(){return true;}
 void writeReg32(int,uint32_t){}
 uint32_t readReg32(int r){return r==1?0:r==2?0x7000:r==4?0x58:r==5?(busy?0x60:0x58):0;}
} mock;
namespace NGreen {Mock* callback=&mock;}
static IOReturn wrapWaitForStamp("""+w+r"""
int main(){
 unsigned stamp=0;
 int a=wrapWaitForStamp(nullptr,8,3,&stamp);
 printf("K3 no ACK result=%d stamp=%u origCalls=%d\n",a,stamp,nativeCalls);
 assert(!a && !nativeCalls && stamp==3);
 mock.busy=true;
 int b=wrapWaitForStamp(nullptr,8,4,&stamp);
 printf("K3 busy orig=-7 result=%d stamp=%u origCalls=%d\n",b,stamp,nativeCalls);
 assert(!b && nativeCalls==1 && stamp==4);
 Gen11::gGfxAccelStartDone=true;
 assert(wrapWaitForStamp(nullptr,8,5,&stamp)==-7);
}
""")
    m=one('244-*/source')
    source=(m/'queue-candidate.m').read_text().replace('__attribute__((constructor))','')
    fake=one('244-*/tests/test_metal_v444.py').read_text().split('V444_LAZY_SYNC_TEST = r"""')[1].split('// 1. Verify')[0]
    fake=fake.replace('int main(void)', 'static id nil_blit(id cb,SEL s){return nil;}\nint main(void)')
    probe('lazy',source+'\n'+fake+r"""
 FakeCBV444 *cb=[FakeCBV444 new]; cb.device=dev;cb.commandQueue=q1;
 v9mtl_maybe_refresh_live_flags();g_comp_preinit=0;
 g_orig_compEnc=mock_blit_enc;
 g_orig_blitEnc=nil_blit;
 note_cb_event_wait(cb);
 id enc=hook_compEnc(cb,g_sel_compEnc);
 printf("M1 failures=%llu successful_drains=%llu returned_compute=%d\n",g_stat_sync_encoder_failures,g_stat_consumer_ccs_drains,enc!=nil);
 assert(g_stat_sync_encoder_failures==1 && !g_stat_consumer_ccs_drains && enc!=nil);
 take_cb_snapshot(cb,NULL);
 [cb release];[q1 release];[q2 release];[dev release];[g_fake_enc release];
 }return 0;}
""",True,['-I',m])
    probe('plugin',r"""
#include "xe_clvm_igc_plugin.cpp"
#include <cassert>
static CTranslationBlockIface *received=nullptr;
static void record(CTranslationBlockIface *p){received=p;}
int main(){
 XeTranslationBlockProxy inner(nullptr);
 auto *p=new XeTranslationBlockProxy(&inner);
 g_real_igc_delete=record;
 g_tls_ctx.active=1;
 xe_igc_Delete(p);
 assert(received==&inner);
 p=new XeTranslationBlockProxy(&inner);
 g_tls_ctx.active=0;
 xe_igc_Delete(p);
 printf("O1 same-context forwards inner, outside-context forwards proxy=%d\n",received==p);
 assert(received==p);
 delete p;
}
""",False,['-I',one('239-*/source')])
    xe=one('238-*/source/libxedrv_v29.m').read_text()
    owner=xe[xe.index('typedef struct { id texture; BOOL failed; }'):xe.index('static inline BOOL nc_mip')]
    body=xe[xe.index('static id<MTLTexture> xe_new_mip_scratch('):xe.index('static void install_mipfix(void)')]
    f=one('77-*/工具/fail.m').read_text().split('int main()')[0]
    f=f.replace('static void xe_mip_failed(id t){failures++;}',owner).replace('#include "b.h"',body)
    probe('mip',f+r"""
int main(){@autoreleasepool{
 g_sel_commandBuffer=@selector(commandBuffer);
 Multi *m=[Multi new];
 for(int w:{3,8}){
   failWidth=w;
   w_gen_mip(m,NULL,(id)m);
   printf("X1 widthFail=%d owner=%d copies=%d generated=%d callbacks=%d cumulativeFallbacks=%llu\n",
      w,xe_mip_owner!=NULL,copies,generated,callbacks,g_stat_mipfix_fallbacks);
   assert(!xe_mip_owner && !copies && !generated && !callbacks);
 }
 XeMipCopy ctx={m,NO};xe_mip_owner=&ctx;
 w_gen_mip(m,NULL,(id)m);
 assert(ctx.failed);xe_mip_owner=NULL;[m release];
 printf("X1 owner failure flag=%d\n",ctx.failed);
}}
""".replace('for(int w:{3,8})','for(int w=3;w<=8;w+=5)'),True)
