from pathlib import Path
import tempfile,subprocess,hashlib
out=Path(__file__).resolve().parent
root=out.parent
def unique(p):
    f,=root.glob(p)
    print(f.relative_to(root),hashlib.sha256(f.read_bytes()).hexdigest(),flush=True)
    return f
hdr=unique("246-*/userland/source/v9hdr10sync_v4_10.m")
t=unique("246-*/userland/tests/test_hdr10_v410_unit.m")
xe=unique("238-*/source/libxedrv_v29.m")
k=unique("246-*/kernel/source/kern_gen11.cpp")
for f in ["ASUSResetPendingReplay.hpp","ASUSSharedResetOrder.hpp","ASUSCcsRestoreCheck.hpp"]: unique("246-*/kernel/source/"+f)
def test(name,src,flags):
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/name
        p.write_text(src)
        for opt in [['-O2'],['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all']]:
            print(name,*opt,flush=True)
            subprocess.run(['clang++' if name.endswith('cpp') else 'clang',*opt,*flags,str(p),'-o',td+'/probe'],check=True)
            subprocess.run([td+'/probe'],check=True,timeout=30)
objc='-fblocks -fno-objc-arc -fobjc-weak -framework Foundation -framework CoreFoundation -framework IOSurface -framework Metal'.split()
h=t.read_text().split('int main(void)')[0].replace('../source/v9hdr10sync_v4_10.m',str(hdr))
h+=r"""
static id side;
static BOOL native(id self,SEL cmd) {
    hook_cb_commit(self,@selector(commit));
    if(side) hook_cb_commit(side,@selector(commit));
    return YES;
}
static BOOL timed(id self,SEL cmd,uint64_t d) {
    native(self,cmd);
    return d==123;
}
static int eligible(id cb) {
    for(HdrNode *n=g_flights;n;n=n->next) if(n->state.cb==cb) return n->eligible;
    return -1;
}
int main(){@autoreleasepool {
    g_sel_label=@selector(label);
    g_sel_commandQueue=@selector(commandQueue);
    g_sel_waitUntilCompleted=@selector(waitUntilCompleted);
    g_sel_addCompletedHandler=@selector(addCompletedHandler:);
    g_orig_cb_commit=mock_native_commit;
    g_orig_cb_commitAndWait=native;
    g_orig_cb_commitAndWaitDeadline=timed;
    g_ivar_wakeOnCommit=ivar_getOffset(class_getInstanceVariable([V49MockCB class],"_wakeOnCommit"));
    V49MockQueue *qa=[V49MockQueue new], *qb=[V49MockQueue new];
    [qa setLabel:@"RenderBox"]; [qb setLabel:@"RenderBox"];
    for(int i=0;i<4;i++) {
        V49MockCB *a=[[V49MockCB alloc]initWithQueue:qa wake:0];
        V49MockCB *b=[[V49MockCB alloc]initWithQueue:qb wake:0];
        record_cb_xq_surface(a,0x1001,true);
        side=i==1?b:nil;
        if(side) record_cb_xq_surface(b,0x2002,true);
        BOOL ok=i<2?hook_cb_commitAndWait(a,sel_registerName("commitAndWaitUntilSubmitted")):
              hook_cb_commitAndWaitDeadline(a,sel_registerName("commitAndWaitUntilSubmittedWithDeadline:"),i==2?123:124);
        printf("HDR %s result=%d A_eligible=%d B_eligible=%d A_wait=%d B_wait=%d commits=%d/%d\n",
            (const char*[]){"control","nested","deadline-success","deadline-false"}[i],ok,eligible(a),eligible(b),a->_waitCompCalls,b->_waitCompCalls,a->_commitCalls,b->_commitCalls);
        assert(eligible(a)==(i==0||i==2) && eligible(b)==(i==1?1:-1));
        assert(a->_waitCompCalls==(i==0||i==2) && !b->_waitCompCalls);
        [a fireCompleted];[b fireCompleted];side=nil;
        assert(!g_flight_count);
        [a release];[b release];
    }
    [qa release];[qb release];
}return 0;}
"""
test('hdr.m',h,objc+'-framework QuartzCore -framework CoreGraphics'.split())
x=xe.read_text().replace('__attribute__((constructor)) static void xedrv17_init','static void xedrv17_init')
x+=r"""
#include <assert.h>
@interface AuditBuffer : NSObject {
    @public void *mem;
}
@end
@implementation AuditBuffer
- (void*)contents{return mem;}
- (void)dealloc{free(mem);[super dealloc];}
@end
@interface AuditEnc : NSObject {
    @public NSMutableArray *held,*handlers;
}
@end
@implementation AuditEnc
- (id)device{return self;}
- (id)commandBuffer{return self;}
- (id)newBufferWithLength:(NSUInteger)len options:(MTLResourceOptions)opt {
    AuditBuffer *b=[AuditBuffer new]; b->mem=calloc(1,len);return b;
}
- (void)addCompletedHandler:(void (^)(id))h { [handlers addObject:[[h copy] autorelease]]; }
@end
static __weak id first;
static int copies;
static void record(id enc, SEL cmd,id source,NSUInteger off,id target,NSUInteger loc,NSUInteger n) {
    if(!copies++) first=source;
    [((AuditEnc *)enc)->held addObject:source];
}
int main(){@autoreleasepool{
    g_igblit=[AuditEnc class];g_b2b=(IMP)record;g_sel_commandBuffer=@selector(commandBuffer);
    for(int retainMode=0;retainMode<=1;retainMode++){
        AuditEnc *a=[AuditEnc new]; copies=0;
        a->handlers=[NSMutableArray new];
        a->held=retainMode?[NSMutableArray new]:nil;
        uint64_t ev=g_stat_pat_evicts;
        for(int i=1;i<=34;i++) {
            @autoreleasepool{w_fill(a,NULL,(id)a,NSMakeRange(0,1024),MIN(i,33));}
            if(i>=32) {
                @autoreleasepool{
                    printf("Xe retained=%d encode=%d evictions=%llu first_source_alive=%d handlers=%lu\n",
                        retainMode,i,g_stat_pat_evicts-ev,first!=nil,(unsigned long)a->handlers.count);
                    assert((first!=nil)==(retainMode||i<34));
                }
            }
        }
        assert(copies==34 && g_stat_pat_evicts-ev==1);
        for(void (^h)(id) in a->handlers)h(a);
        [a->handlers release];[a->held release];
        // Keep the two fake devices distinct for the process lifetime.
    }
}return 0;}
"""
test('pattern.m',x,objc+['-I',str(xe.parent)])
import re
s=k.read_text()
def block(a,b):
    i=s.index(a)
    return s[i:s.index(b,i)]
cap=block('static ASUSResetPendingReplay::PreResetState xeRecCapturePreReset(void *acc, uint32_t engine) {','static bool xeRecResubmitPendingIfDropped')
resub=block('static bool xeRecResubmitPendingIfDropped(void *acc, uint32_t engine, const ASUSResetPendingReplay::PreResetState &pre) {','static bool xeRecResetGraphicsEngine')
guard=block('const bool sibHwsOk =','bool sibTailHeld')
call=block('const bool ccsQualified = sib != 1','ASUSGpuResetDiag::snapStreamer')
c=r"""
#include "ASUSResetPendingReplay.hpp"
#include "ASUSCcsRestoreCheck.hpp"
#include "ASUSSharedResetOrder.hpp"
#include <cassert>
#include <cstdio>
#include <cstring>
static uint32_t sib,calls;
static uint8_t ctx[256],mockAcc;
static ASUSResetPendingReplay::CcsItem item{(uint64_t)ctx,128,0,0,0,0};
static uint64_t slots[4]={0,0,44,0};
namespace ASUSUiTimeoutDiag {
template<class T> bool read(uint64_t p,uint64_t off,T &v){
    if(p==33 && off==0x30){assert(sizeof(v)==sizeof(slots));memcpy(&v,slots,sizeof(v));return true;}
    if(p==44 && !off){assert(sizeof(v)<=sizeof(item));memcpy(&v,&item,sizeof(v));return true;}
    uint64_t a=0;
    if(p==(uint64_t)&mockAcc && off==0x1250)a=22;
    else if(p==22 && off==0xca0+sib*8)a=33;
    else if(p==33 && off==0x28)a=55;
    else if(p==55 && !off)a=sib;
    else if(p==33 && off==0x1c04)a=7;
    else if(p==33 && (off==0x50||off==0x1c3c||off==0x1c40))a=0;
    else if(p==44 && off==8)a=item.tail;
    else if(p==(uint64_t)ctx && off==0xc9)a=ctx[0xc9];
    else return false;
    assert(sizeof(v)<=8);memcpy(&v,&a,sizeof(v));return true;
}
}
static void submit(void *cs,uint32_t f){assert((uint64_t)cs==33 && f==128);calls++;}
static auto gOrgCs5Submit=&submit;
static int gAsusBcsNofaultCopy=1;
static uint32_t gRecExtraByEngine[6];
static uint32_t """+', '.join(sorted(set(re.findall(r'\bgRec\w+',resub))-{'gRecExtraByEngine'}))+';\n'+cap+resub+r"""
struct Readback{uint32_t target,value;};
static void run(uint32_t engine,uint32_t observed,bool changed=false) {
    gRecPendFixOn=1;calls=0;ctx[0xc9]=0;
    sib=engine;auto acc=&mockAcc;
    uint32_t snap[]={0x8000},did=0;
    auto preShared=xeRecCapturePreReset(acc,sib);
    if(changed)item.tail+=8;
    auto preSib=xeRecCapturePreReset(acc,sib);
    Readback hws{snap[0],observed};
    auto ccsReadback=sib?ASUSCcsRestoreCheck::check(snap[0],hws.target,hws.value,false,true,true,
       [&](){return observed;},[](uint32_t){}):ASUSCcsRestoreCheck::NotChecked;
""" +guard+call+r"""
    printf("NG sibling=%s readback=%08x hws_ok=%d changed_tail=%d extra_submit=%u force_restore=%u\n",
       sib?"CCS":"RCS",observed,sibHwsOk,changed,calls,ctx[0xc9]);
    assert(calls==(!changed && (!sib||observed==snap[0])) && calls==ctx[0xc9] && did==calls*16);
}
int main(){
    for(int e=0;e<2;e++) {
        run(e,0x8000);run(e,0);run(e,0x9000);run(e,UINT32_MAX);run(e,0x8000,true);
    }
    namespace O=ASUSSharedResetOrder;
    for(int mode=0;mode<=1;mode++) {
        O::Window w{};w.stage=O::Armed;w.image[0]=0x8000;w.ccsHws=0x9000;w.scheduler=1;w.ctx=2;
        O::beforeReplay(w,1,1,2,[](){return true;},
          [&](uint32_t reg)->uint32_t{return reg==0x1a080?0x9000:reg==0x229c?mode*0x8000:0;},
          [](){return Readback{0x8000,0x8000};});
        auto stage=O::finish(w.stage,0x8000,0x8000);
        bool early=O::restored(stage,0x8000,0x8000);
        printf("NG early mode_bit=%d verified=%d readback_failed=%d restored=%d\n",mode,stage==O::Verified,stage==O::ReadbackFailed,early);
        assert(early && (mode?stage==O::Verified:stage==O::ReadbackFailed));
    }
}
"""
test("reset.cpp",c,['-std=c++17','-I',str(k.parent)])
# Test three limited counterfactuals only inside the generated units.
print("COUNTERFACTUALS — temporary test units only",flush=True)
guarded_hdr=hdr.read_text().replace('    id raw_wait_cb;', '    id owner; id raw_wait_cb;').replace('else if (t_deferred_action) {','else if (t_deferred_action && t_deferred_action->owner==self) {').replace('t_deferred_action = &act;', 'act.owner=self; t_deferred_action = &act;')
assert guarded_hdr.count('t_deferred_action->owner==self')==3
hh=h.replace('#include "'+str(hdr)+'"',guarded_hdr).replace('i==0||i==2','i!=3').replace('(i==1?1:-1)','(i==1?0:-1)')
test('owner.m',hh,objc+'-framework QuartzCore -framework CoreGraphics'.split())
pin='''if (pat4 && cb && !cb.retainedReferences) {
        [cb addCompletedHandler:^(id<MTLCommandBuffer> done){(void)p;(void)done;}];
    }
    if (!borrowed) [p release];'''
xx=x.replace('if (!borrowed) [p release];',pin).replace('- (id)device{return self;}','- (BOOL)retainedReferences{return held!=nil;}\n- (id)device{return self;}').replace('assert((first!=nil)==(retainMode||i<34));','assert(first!=nil);')
test('hold.m',xx,objc+['-I',str(xe.parent)])
cc=c.replace('if (ccsQualified && preShared.valid','if (sibHwsOk && ccsQualified && preShared.valid').replace('(!sib||observed==snap[0])','(observed==snap[0])')
test('readback.cpp',cc,['-std=c++17','-I',str(k.parent)])
print("ALL EXPECTED OBSERVATIONS MATCH",flush=True)
