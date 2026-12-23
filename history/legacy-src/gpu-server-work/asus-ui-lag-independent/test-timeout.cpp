#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <assert.h>
#include <stdio.h>
#include "candidate/src/NootedGreen/ASUSBcsBatchTrace.hpp"
using mach_vm_address_t=uint64_t;
struct KernelPatcher;
static uint64_t clockNs=0;
static uint64_t mach_absolute_time() { return ++clockNs; }
static void absolutetime_to_nanoseconds(uint64_t x,uint64_t *p) { *p=x; }
static void *current_thread() { return reinterpret_cast<void *>(0x1234); }
constexpr uint64_t base=0xffff800000000000ull;
static uint8_t memory[0x10000];
static uint64_t failAddress=0;
static uint64_t copy(uint64_t from,uint64_t to,uint64_t n) {
    if (from==failAddress || from<base || from-base>sizeof(memory) || n>sizeof(memory)-(from-base)) return 0;
    memcpy(reinterpret_cast<void *>(to),memory+from-base,n); return n;
}
static mach_vm_address_t gAsusBcsNofaultCopy=reinterpret_cast<uint64_t>(copy);
#include "candidate/src/NootedGreen/ASUSUiTimeoutDiag.hpp"
using namespace ASUSUiTimeoutDiag;
constexpr uint64_t machine=base,acc=base+0x2000,sched=base+0x4000,cs=base+0x6000;
constexpr uint64_t array=base+0x8000,returned=base+0x8300,ctx=base+0x8400,channel=base+0x8500;
constexpr uint64_t ring=base+0x8700,desc=base+0x9000,vt=base+0x9100;
template<class T> static void put(uint64_t p,T v) { memcpy(memory+p-base,&v,sizeof(v)); }
static unsigned timeoutCalls=0,activeCalls=0;
static bool empty=false;
static bool nativeProgress(void *,uint32_t) { return false; }
static void nativeActive(void *,uint32_t engine,void **f,uint64_t *elapsed,void **s) {
    ++activeCalls; assert(engine==1);
    if (reinterpret_cast<uint64_t>(f)>=base) {
        put(reinterpret_cast<uint64_t>(f),empty?uint64_t(0):ctx);
        put(reinterpret_cast<uint64_t>(s),uint64_t(0)); put(reinterpret_cast<uint64_t>(elapsed),uint64_t(99));
    } else { *f=empty?nullptr:reinterpret_cast<void *>(ctx); *s=nullptr; *elapsed=99; }
}
static void *nativeTimeout(void *m,int32_t index) {
    ++timeoutCalls; assert(reinterpret_cast<uint64_t>(m)==machine); assert(index==30);
    assert(!progress(reinterpret_cast<void *>(sched),1));
    void *f=nullptr,*s=nullptr; uint64_t elapsed=0;
    active(reinterpret_cast<void *>(sched),1,&f,&elapsed,&s);
    return empty?nullptr:reinterpret_cast<void *>(channel);
}
int main(int argc,char **argv) {
    static_assert(sizeof(Stamp)==80 && sizeof(Context)==40 && sizeof(Active)==168 && sizeof(Record)==352);
    put(machine+0x10,acc); put(machine+0x30,uint32_t(64)); put(machine+0x28,array);
    put(machine+0x104+30*24,uint32_t(77)); put(machine+0x100+30*24,uint32_t(70));
    put(array+30*8,returned); put(returned,uint32_t(70));
    put(acc+0x1190,uint64_t(0x2c68c4f01ull)); put(acc+0x1250,sched);
    put(acc+0x11a0,uint32_t(60)); put(acc+0x11a4,uint32_t(63));
    put(sched,vt); put(sched+0xca0+8,cs); put(cs+0x28,desc); put(desc,uint32_t(0x201));
    put(cs+0x50,uint32_t(0)); put(cs+0x1c40,uint64_t(123));
    put(ctx+0x7c,uint32_t(19)); put(ctx+0xb8,channel); put(channel+0x20,uint32_t(30));
    put(channel+0x130,ring); put(ring+0x38,uint32_t(30));
    originalTimeout=reinterpret_cast<uint64_t>(nativeTimeout); originalActive=reinterpret_cast<uint64_t>(nativeActive);
    originalProgress=reinterpret_cast<uint64_t>(nativeProgress);
    schedulerVtable=vt;
    assert(timeout(reinterpret_cast<void *>(machine),30)==reinterpret_cast<void *>(channel));
    assert(timeoutCalls==1 && activeCalls==1 && buffer.next==0);
    ready=true;
    timeout(reinterpret_cast<void *>(machine),30);
    // Native output arguments live on the user stack in this harness, outside
    // the synthetic kernel range. Production must mark them unreadable, never
    // follow a zero-filled output as if it were a valid null native output.
    assert(buffer.records[0].before.valid==15 && buffer.records[0].active.valid==2);
    assert(buffer.records[0].active.first.valid==0 && buffer.records[0].end==1);
    assert(buffer.records[0].result==channel);
    assert(buffer.records[0].before.reserved==1 && buffer.records[0].after.reserved==1);
    failAddress=returned;
    empty=true; timeout(reinterpret_cast<void *>(machine),30);
    assert(buffer.records[1].before.valid==7 && buffer.records[1].result==0);
    failAddress=0;
    owner=0x5678; timeout(reinterpret_cast<void *>(machine),30);
    assert(buffer.busy==1 && buffer.next==2); owner=0;
    for (unsigned i=0;i<20;i++) timeout(reinterpret_cast<void *>(machine),30);
    assert(buffer.next==8 && buffer.records[7].end==8 && timeoutCalls==24 && activeCalls==24);
    // Test the paused-output copier directly, including null and failed object.
    Context c={}; context(c,ctx); assert(c.valid==7 && c.id==19 && c.channelIndex==30 && c.ringIndex==30);
    Context null={}; context(null,0); assert(null.valid==0);
    failAddress=ctx+0x7c; Context failed={}; context(failed,ctx); assert(failed.valid==0);
    failAddress=0; Record paused={}; paused.before=buffer.records[0].before;
    owner=reinterpret_cast<uint64_t>(current_thread()); scope=&paused; empty=false;
    active(reinterpret_cast<void *>(sched),1,reinterpret_cast<void **>(base+0x9800),
           reinterpret_cast<uint64_t *>(base+0x9810),reinterpret_cast<void **>(base+0x9820));
    assert(paused.active.valid==3 && paused.active.first.valid==7 && paused.active.first.id==19);
    Record noActive={}; noActive.before=paused.before; scope=&noActive; empty=true;
    active(reinterpret_cast<void *>(sched),1,reinterpret_cast<void **>(base+0x9800),
           reinterpret_cast<uint64_t *>(base+0x9810),reinterpret_cast<void **>(base+0x9820));
    assert(noActive.active.valid==3 && noActive.active.first.object==0 && noActive.active.second.object==0);
    scope=nullptr; owner=0;
    puts("PASS: original exactly once, return identity, bounded eight records, busy path, unreadable outputs, failed stamp/object reads, null contexts");
    printf("ABI Stamp=%zu Active=%zu Record=%zu Buffer=%zu\n",sizeof(Stamp),sizeof(Active),sizeof(Record),sizeof(Buffer));
    if (argc==2) { FILE *f=fopen(argv[1],"wb"); assert(f); assert(fwrite(&buffer,1,sizeof(buffer),f)==sizeof(buffer)); fclose(f); }
}
