#include "ASUSStopContractPlan.hpp"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <vector>
#include <sys/mman.h>
#include <unistd.h>
namespace P=ASUSStopContract;
#include "runtime-functions-under-test.inc"
namespace R=ASUSStopContractRuntime;
struct HostContext {
    unsigned long result;
    unsigned originals=0,legacyBodies=0,pre=0,post=0;
};
static unsigned long nativeOriginal(void *that){auto &s=*static_cast<HostContext *>(that);++s.originals;return s.result;}
struct HostCallback {unsigned long (*ostopGraphicsEngine)(void *)=nativeOriginal;};
static HostCallback hostCallback;
static HostCallback *callback=&hostCallback;
#define FunctionCast(name,address) (address)
static uintptr_t observedCaller;
__attribute__((noinline)) static unsigned long testHook(void *that){
    observedCaller=reinterpret_cast<uintptr_t>(__builtin_return_address(0));
#include "guard-under-test.inc"
    auto &s=*static_cast<HostContext *>(that);++s.legacyBodies;++s.pre;
    const auto result=callback->ostopGraphicsEngine(that);++s.post;return result;
}
#undef FunctionCast
static void put32(std::vector<uint8_t>&b,size_t off,uint32_t n){for(unsigned i=0;i<4;++i)b[off+i]=uint8_t(n>>(8*i));}
static size_t findCommand(const std::vector<uint8_t>&b,uint32_t wanted){
    size_t off=32;for(uint32_t i=0;i<P::u32(b.data()+16);++i){if(P::u32(b.data()+off)==wanted)return off;off+=P::u32(b.data()+off+4);}assert(false);return 0;
}
int main(int argc,char **argv){
    assert(argc==2);std::ifstream input(argv[1],std::ios::binary);assert(input);
    std::vector<uint8_t> original((std::istreambuf_iterator<char>(input)),{});
    const auto *p=original.data();const size_t n=original.size();size_t rejected=0;
    assert(P::preflight(p,n)&&P::preflight(p,P::TextBytes));
    assert(!P::preflight(nullptr,n)&&!P::preflight(p,0)&&!P::preflight(p,31)&&!P::preflight(p,P::TextBytes-1));
    assert(!P::admittedBase(p,n,0)&&!P::admittedBase(p,n,UINTPTR_MAX-P::PoweroffReturn+1));
    assert(P::admittedBase(p,n,UINTPTR_MAX-P::PoweroffReturn)==UINTPTR_MAX-P::PoweroffReturn);
    const size_t uuid=findCommand(original,0x1b),segment=findCommand(original,0x19);
    auto reject=[&](size_t off){auto b=original;b[off]^=0x80;assert(!P::preflight(b.data(),b.size()));++rejected;};
    for(size_t j=0;j<16;++j)reject(uuid+8+j);
    for(size_t j=0;j<sizeof(P::EntryBytes);++j)reject(P::StopEntry+j);
    for(size_t j=0;j<sizeof(P::SelectorBytes);++j)reject(P::Selector+j);
    for(size_t j=0;j<sizeof(P::CallBytes);++j)reject(P::CallWindow+j);
    for(size_t j=0;j<sizeof(P::ServiceEntryBytes);++j)reject(P::ServiceStopEntry+j);
    for(size_t j=0;j<sizeof(P::ServiceCallBytes);++j)reject(P::ServiceCallWindow+j);
    for(size_t j: {size_t(0),size_t(4),size_t(12),segment+24,segment+32,segment+40,segment+48,segment+60})reject(j);
    for(auto pair: {std::pair<size_t,uint32_t>{16,0xffffffffu},{20,0xffffffffu},{segment+4,0u},
                   {segment+4,7u},{segment+4,71u},{segment+4,0xffffffffu},{segment+64,0xffffffffu},
                   {uuid+4,23u},{uuid+4,25u},{uuid,0x7fffffffu}}){
        auto b=original;put32(b,pair.first,pair.second);assert(!P::preflight(b.data(),b.size()));++rejected;
    }
    uint32_t seed=0x7161d3u;auto malformed=original;
    for(unsigned k=0;k<10000;++k){
        seed=seed*1664525u+1013904223u;const size_t off=(k&1)?16:20;
        put32(malformed,off,seed|0x80000000u);assert(!P::preflight(malformed.data(),malformed.size()));++rejected;
        put32(malformed,off,P::u32(p+off));
    }
    const uintptr_t fakeBase=0xffffff7f12340000ull;
    assert(P::admittedBase(p,n,fakeBase)==fakeBase);
    assert(P::classify(fakeBase,fakeBase+P::PoweroffReturn)==P::Poweroff);
    assert(P::classify(fakeBase,fakeBase+P::ServiceStopReturn)==P::ServiceStop);
    for(unsigned k=0;k<100000;++k){
        seed=seed*1664525u+1013904223u;const uintptr_t caller=fakeBase+seed;
        const auto expected=caller==fakeBase+P::PoweroffReturn?P::Poweroff:
                            caller==fakeBase+P::ServiceStopReturn?P::ServiceStop:P::Legacy;
        assert(P::classify(fakeBase,caller)==expected&&P::classify(0,caller)==P::Legacy);
        assert(P::classify(UINTPTR_MAX,caller)==P::Legacy);
    }
    for(uintptr_t other:{fakeBase+P::PoweroffReturn-1,fakeBase+P::PoweroffReturn+1,
                        fakeBase+P::ServiceStopReturn-1,fakeBase+P::ServiceStopReturn+1,uintptr_t(0)})
        assert(P::classify(fakeBase,other)==P::Legacy);

    // Execute detached CALL/RET and tail-JMP stubs only; all native bodies are
    // replaced with our compiled guard and a counter-only original mock.
    const size_t mapSize=(P::TextBytes+4095)&~size_t(4095);
    auto *memory=static_cast<uint8_t *>(mmap(nullptr,mapSize,PROT_READ|PROT_WRITE,MAP_ANON|MAP_PRIVATE,-1,0));assert(memory!=MAP_FAILED);
    const uint8_t subRsp[]={0x48,0x83,0xec,0x08},tail[]={0x48,0x83,0xc4,0x08,0xc3};
    for(size_t call:{size_t(0x2aa6a),size_t(0x2645e)}){
        std::memcpy(memory+call-4,subRsp,sizeof(subRsp));std::memcpy(memory+call,p+call,5);std::memcpy(memory+call+5,tail,sizeof(tail));
    }
    const uint8_t jump[]={0xff,0x25,0,0,0,0};std::memcpy(memory+P::StopEntry,jump,sizeof(jump));
    const auto hook=reinterpret_cast<uintptr_t>(&testHook);std::memcpy(memory+P::StopEntry+6,&hook,sizeof(hook));
    std::memcpy(memory+0x7deae,p+0x7deae,5); // actual native displayModeWillChange tail-JMP
    assert(mprotect(memory,mapSize,PROT_READ|PROT_EXEC)==0);
    size_t executions=0,callExecutions=0,tailExecutions=0;
    for(uint32_t optIn:{0U,1U})for(uint32_t enabled:{0U,1U}){
        R::requested=optIn;R::enabledBase=enabled?reinterpret_cast<uintptr_t>(memory):0;
        for(unsigned long result:{0UL,1UL,2UL,0x123456789abcdef0UL,~0UL}){
            for(size_t entry:{size_t(0x2aa66),size_t(0x2645a),size_t(0x7deae)}){
                const bool direct=entry!=0x7deae;
                const bool shouldBypass=optIn&&enabled&&direct;
                const auto callsBefore=R::nativeCalls,exitsBefore=R::poweroffExits+R::serviceStopExits;
                HostContext state{result};const auto returned=reinterpret_cast<unsigned long(*)(void *)>(memory+entry)(&state);
                assert(returned==result&&state.originals==1);
                assert(state.pre==unsigned(!shouldBypass)&&state.post==unsigned(!shouldBypass));
                assert(state.legacyBodies==unsigned(!shouldBypass));
                assert(R::nativeCalls==callsBefore+unsigned(shouldBypass));
                assert(R::poweroffExits+R::serviceStopExits==exitsBefore+unsigned(shouldBypass));
                if(direct)assert(observedCaller==reinterpret_cast<uintptr_t>(memory)+(entry==0x2aa66?P::PoweroffReturn:P::ServiceStopReturn));
                else assert(P::classify(reinterpret_cast<uintptr_t>(memory),observedCaller)==P::Legacy);
                if(shouldBypass)assert(R::lastNativeResultLow8==(result&0xffU));
                ++executions;if(direct)++callExecutions;else ++tailExecutions;
            }
        }
    }
    assert(munmap(memory,mapSize)==0);
    std::printf("{\"pass\":true,\"corruptions_rejected\":%zu,\"policy_samples\":100000,\"compiled_guard_differential_cases\":%zu,\"native_call_entry_jump_executions\":%zu,\"native_mode_tail_jump_executions\":%zu,\"hardware_io\":false}\n",rejected,executions,callExecutions,tailExecutions);
}
