#include "src/ObserveCore.hpp"
#include <cassert>
#include <cstring>
#include <cstdio>
#include <fstream>
#include <thread>
#include <vector>
using IOService=int;
using mach_vm_address_t=uintptr_t;
static RTCObserve::Buffer buffer;
static mach_vm_address_t originalRead=0,originalStart=0;
#define FunctionCast(fn,addr) reinterpret_cast<decltype(&fn)>(addr)
#include "host-wrappers.inc"
static unsigned reads=0,starts=0;
static void *receiver=reinterpret_cast<void *>(0x12345000);
static int provider;
static uint8_t nativeRead(void *that,uint32_t offset) {
    assert(that==receiver);++reads;return offset==0xb7?0x1f:0;
}
static bool fail=false;
static bool nativeStart(void *that,IOService *p) {
    assert(that==receiver && p==&provider);++starts;
    for(unsigned i=0;i<256;i++) assert(readRTC(that,i)==(i==0xb7?0x1f:0));
    return !fail;
}
int main(int argc,char **argv) {
    originalRead=reinterpret_cast<uintptr_t>(nativeRead);originalStart=reinterpret_cast<uintptr_t>(nativeStart);
    assert(startRTC(receiver,&provider));assert(starts==1 && reads==256 && !buffer.claimed);
    buffer=RTCObserve::Buffer{};buffer.hookState=3;buffer.copiedRead=6;buffer.copiedStart=6;
    assert(startRTC(receiver,&provider));assert(starts==2 && reads==512 && buffer.completed && buffer.result);
    for(unsigned i=0;i<8;i++) assert(buffer.records[i].state==2 && buffer.records[i].offset==0xb0+i && buffer.records[i].receiver==reinterpret_cast<uint64_t>(receiver));
    assert(buffer.records[7].value==0x1f && !buffer.activeReceiver);
    auto snapshot=buffer;buffer.observe(reinterpret_cast<uint64_t>(receiver),0xb7,0);assert(buffer.records[7].value==0x1f);
    assert(startRTC(receiver,&provider));assert(starts==3 && reads==768 && buffer.startCalls==2 && buffer.records[7].value==0x1f);
    if(argc>1) {std::ofstream out(argv[1],std::ios::binary);out.write(reinterpret_cast<const char *>(&snapshot),sizeof(snapshot));}
    buffer=RTCObserve::Buffer{};buffer.hookState=3;buffer.copiedRead=6;buffer.copiedStart=6;fail=true;
    assert(!startRTC(receiver,&provider));assert(buffer.completed && !buffer.result && starts==4 && reads==1024);
    RTCObserve::Buffer b;b.hookState=3;assert(b.begin(0x1000));assert(!b.begin(0x2000));
    b.observe(0x2000,0xb0,99);b.observe(0x1000,0xaf,99);b.observe(0x1000,0xb8,99);assert(!b.records[0].state);
    std::vector<std::thread> threads;
    for(unsigned n=0;n<8;n++) threads.emplace_back([&,n]{for(unsigned j=0;j<1000;j++) b.observe(0x1000,0xb0+n,(uint8_t)(n*17));});
    for(auto &t:threads)t.join();b.end(true);
    for(unsigned n=0;n<8;n++) assert(b.records[n].state==2 && b.records[n].value==n*17 && b.records[n].offset==0xb0+n);
    {
        RTCObserve::Buffer contested;contested.hookState=3;assert(contested.begin(0x4000));
        std::vector<std::thread> contenders;
        for(unsigned n=0;n<8;n++) contenders.emplace_back([&,n]{for(unsigned j=0;j<1000;j++) contested.observe(0x4000,0xb0,(uint8_t)n);});
        for(auto &t:contenders)t.join();contested.end(true);
        assert(contested.records[0].state==2 && contested.records[0].value<8 && contested.records[0].receiver==0x4000);
    }
    const uint8_t prefix[]={0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x55,0x41,0x54,0x53,0x50,0x89,0xf3};
    const uint8_t lengths[]={6,8,10,12,13,14,16};
    for(uint8_t n:lengths) for(bool absolute:{false,true}) {
        uint8_t trampoline[64]={};memcpy(trampoline,prefix,n);
        auto w=reinterpret_cast<uintptr_t>(trampoline);auto native=w+0x1000;
        if(absolute){trampoline[n]=0xff;trampoline[n+1]=0x25;uint64_t target=native+n;memcpy(trampoline+n+6,&target,8);}
        else {trampoline[n]=0xe9;int32_t delta=0x1000-5;memcpy(trampoline+n+1,&delta,4);}
        assert(RTCObserve::verify(w,native,prefix,lengths,sizeof(lengths))==n);
        assert(!RTCObserve::verify(w,native+1,prefix,lengths,sizeof(lengths)));
        trampoline[0]^=1;assert(!RTCObserve::verify(w,native,prefix,lengths,sizeof(lengths)));
    }
    {
        const uint8_t prefixStart[]={0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x55,0x41,0x54,0x53,0x48,0x83,0xec,0x68};
        const uint8_t allowedStart[]={6,8,10,12,13,17};
        for(uint8_t n:allowedStart) {
            uint8_t buf[64]={};memcpy(buf,prefixStart,n);buf[n]=0xff;buf[n+1]=0x25;
            auto native=reinterpret_cast<uintptr_t>(buf)+0x1000;uint64_t to=native+n;memcpy(buf+n+6,&to,8);
            assert(RTCObserve::verify(reinterpret_cast<uintptr_t>(buf),native,prefixStart,allowedStart,sizeof(allowedStart))==n);
        }
    }
    puts("PASS: exact production wrappers call original once; args/result unchanged; startup-only first-byte capture; failed start; no retry; bounds/receiver; concurrent records; audited jumpbacks");
}
