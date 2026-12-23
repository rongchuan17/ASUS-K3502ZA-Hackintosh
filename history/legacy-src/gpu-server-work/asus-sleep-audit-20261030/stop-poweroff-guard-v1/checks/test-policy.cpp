#include "../project/src/NootedGreen/ASUSStopPoweroffPlan.hpp"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <vector>
#include <sys/mman.h>
#include <unistd.h>
namespace P=ASUSStopPoweroff;
static uintptr_t admitted,observed;
static bool decision;
__attribute__((noinline)) static void testHook(){
    observed=reinterpret_cast<uintptr_t>(__builtin_return_address(0));
    decision=P::isPoweroff(admitted,observed);
}
static void put32(std::vector<uint8_t>&b,size_t o,uint32_t n){for(unsigned i=0;i<4;++i)b[o+i]=uint8_t(n>>(8*i));}
static size_t findCommand(const std::vector<uint8_t>&b,uint32_t wanted){
    size_t o=32;for(uint32_t i=0;i<P::u32(b.data()+16);++i){if(P::u32(b.data()+o)==wanted)return o;o+=P::u32(b.data()+o+4);}assert(false);return 0;
}
int main(int argc,char **argv){
    assert(argc==2);std::ifstream input(argv[1],std::ios::binary);assert(input);
    std::vector<uint8_t> original((std::istreambuf_iterator<char>(input)),{});
    const auto *p=original.data();const size_t n=original.size();size_t rejected=0;
    assert(P::preflight(p,n));assert(P::preflight(p,P::TextBytes));
    assert(!P::preflight(nullptr,n));assert(!P::preflight(p,0));assert(!P::preflight(p,31));
    assert(!P::preflight(p,P::TextBytes-1));assert(P::admittedReturn(p,n,0)==0);
    assert(P::admittedReturn(p,n,UINTPTR_MAX-P::PoweroffReturn+1)==0);
    assert(P::admittedReturn(p,n,UINTPTR_MAX-P::PoweroffReturn)==UINTPTR_MAX);
    const size_t uuid=findCommand(original,0x1b),segment=findCommand(original,0x19);
    auto reject=[&](size_t off){auto b=original;b[off]^=0x80;assert(!P::preflight(b.data(),b.size()));++rejected;};
    for(size_t j=0;j<16;++j)reject(uuid+8+j);
    for(size_t j=0;j<sizeof(P::EntryBytes);++j)reject(P::StopEntry+j);
    for(size_t j=0;j<sizeof(P::SelectorBytes);++j)reject(P::Selector+j);
    for(size_t j=0;j<sizeof(P::CallBytes);++j)reject(P::CallWindow+j);
    for(size_t j: {size_t(0),size_t(4),size_t(12),segment+24,segment+32,segment+40,segment+48,segment+60})reject(j);
    for(auto pair: {std::pair<size_t,uint32_t>{16,0xffffffffu},{20,0xffffffffu},{segment+4,0u},
                   {segment+4,7u},{segment+4,71u},{segment+4,0xffffffffu},{segment+64,0xffffffffu},
                   {uuid+4,23u},{uuid+4,25u},{uuid,0x7fffffffu}}){
        auto b=original;put32(b,pair.first,pair.second);assert(!P::preflight(b.data(),b.size()));++rejected;
    }
    // Exercise malformed headers at the real mapped length under ASan/UBSan.
    uint32_t seed=0x7161d3u;auto malformed=original;for(unsigned k=0;k<10000;++k){
        seed=seed*1664525u+1013904223u;const size_t off=(k&1)?16:20;
        put32(malformed,off,seed|0x80000000u);assert(!P::preflight(malformed.data(),malformed.size()));++rejected;
        put32(malformed,off,P::u32(p+off));
    }
    const uintptr_t fakeBase=0xffffff7f12340000ull,pc=P::admittedReturn(p,n,fakeBase);
    assert(pc==fakeBase+P::PoweroffReturn);assert(P::isPoweroff(pc,pc));
    for(unsigned k=0;k<100000;++k){
        seed=seed*1664525u+1013904223u;const uintptr_t caller=fakeBase+seed;
        assert(P::isPoweroff(pc,caller)==(caller==pc));assert(!P::isPoweroff(0,caller));
        assert(P::restoreRcs(seed,false)==(seed!=0));assert(!P::restoreRcs(seed,true));
    }
    for(uintptr_t other: {fakeBase+0x26463,fakeBase+P::PoweroffReturn-1,fakeBase+P::PoweroffReturn+1,uintptr_t(0)})assert(!P::isPoweroff(pc,other));
    assert(!P::restoreRcs(0,false));assert(!P::restoreRcs(0,true));

    // Execute only detached CALL/RET test stubs, never Apple's body or MMIO.
    // The CALL operands come from both native direct call sites. The target uses
    // the Lilu x86_64 absolute entry-JMP shape, preserving the native return PC.
    const size_t mapSize=(P::TextBytes+4095)&~size_t(4095);
    auto *memory=static_cast<uint8_t*>(mmap(nullptr,mapSize,PROT_READ|PROT_WRITE,MAP_ANON|MAP_PRIVATE,-1,0));assert(memory!=MAP_FAILED);
    const uint8_t subRsp[]={0x48,0x83,0xec,0x08},tail[]={0x48,0x83,0xc4,0x08,0xc3};
    for(size_t call: {size_t(0x2aa6a),size_t(0x2645e)}){
        std::memcpy(memory+call-4,subRsp,sizeof(subRsp));std::memcpy(memory+call,p+call,5);
        std::memcpy(memory+call+5,tail,sizeof(tail));
    }
    const uint8_t jump[]={0xff,0x25,0,0,0,0};std::memcpy(memory+P::StopEntry,jump,sizeof(jump));
    const auto hook=reinterpret_cast<uintptr_t>(&testHook);std::memcpy(memory+P::StopEntry+6,&hook,sizeof(hook));
    assert(mprotect(memory,mapSize,PROT_READ|PROT_EXEC)==0);
    admitted=reinterpret_cast<uintptr_t>(memory)+P::PoweroffReturn;
    reinterpret_cast<void(*)()>(memory+0x2aa66)();assert(decision && observed==admitted);
    reinterpret_cast<void(*)()>(memory+0x2645a)();assert(!decision && observed==reinterpret_cast<uintptr_t>(memory)+0x26463);
    admitted=0;reinterpret_cast<void(*)()>(memory+0x2aa66)();assert(!decision);
    assert(munmap(memory,mapSize)==0);
    std::printf("{\"pass\":true,\"corruptions_rejected\":%zu,\"policy_samples\":100000,\"native_call_entry_jump_executions\":3,\"hardware_io\":false}\n",rejected);
}
