#include <stdint.h>
#include <assert.h>
#include <string.h>
#include <stdio.h>
#include <array>
#include <vector>
#include "ASUSFullSleepPlan.hpp"

using IOReturn=uint32_t;
constexpr IOReturn kIOReturnSuccess=0;
static bool stock=false,admit=false;
static bool xeFixEnabled(){return true;}
static bool checkKernelArgument(const char *name){return stock && !strcmp(name,"-ngreenfbdpms");}
namespace ASUSFullSleepRuntime {static bool admitted(){return admit;}}
static uint32_t gXeFbBlcCtl=0,gXeFbBlcDuty=0,gXeFbDpmsN=0;
static bool gXeFbFake=false;
static std::vector<uint64_t> events,writes;
static std::vector<std::array<uint32_t,4>> calls;
static IOReturn nativeResult=0;
static uint32_t &field(void *p,unsigned off){return *reinterpret_cast<uint32_t *>(static_cast<uint8_t *>(p)+off);}
static void asusSleepTraceS2(uint32_t event,void *p,uint32_t detail=0){
    events.push_back(event);events.push_back(field(p,0x4284));events.push_back(detail);
}
struct Callback {
    uint32_t readReg32(uint32_t r){assert(r==0xc8250 || r==0xc8258);return r==0xc8250?0x8abc0000:0x1234;}
    void writeReg32(uint32_t r,uint32_t v){writes.push_back(uint64_t(r)<<32|v);}
};
struct NGreen {static Callback *callback;};
static Callback cb;
Callback *NGreen::callback=&cb;
struct Gen11 {
    struct Original {uintptr_t oSetFramebufferPowerState;};
    static Original *callback;
    static IOReturn wrapSetFramebufferPowerState(void *,unsigned int);
    static IOReturn baseline(void *,unsigned int);
};
static IOReturn native(void *p,unsigned request){
    calls.push_back({field(p,0x1dc),field(p,0x4284),request,uint32_t(gXeFbFake)});
    field(p,0x4284)=request>2?2:request;
    return nativeResult; // may represent an error after partial hardware work
}
static Gen11::Original original{reinterpret_cast<uintptr_t>(native)};
Gen11::Original *Gen11::callback=&original;
#define FunctionCast(origin,address) reinterpret_cast<IOReturn(*)(void *,unsigned int)>(address)
#define IOLog(...) ((void)0)
#include "candidate-wrapper.inc"
#include "baseline-wrapper.inc"

struct alignas(16) Frame {unsigned char bytes[0x5000]{};};
struct Snapshot {
    uint32_t power,ctl,duty,count;bool fake;
    std::vector<uint64_t> events,writes;
    std::vector<std::array<uint32_t,4>> calls;
    IOReturn result;
    bool operator==(const Snapshot &s)const{
        return power==s.power && ctl==s.ctl && duty==s.duty && count==s.count && fake==s.fake &&
               events==s.events && writes==s.writes && calls==s.calls && result==s.result;
    }
};
using Function=IOReturn(*)(void *,unsigned);
static Snapshot run(Function fn,unsigned fb,unsigned cur,unsigned req,bool fake,IOReturn ret){
    Frame f;field(&f,0x1dc)=fb;field(&f,0x4284)=cur;field(&f,0x49e0)=2;
    gXeFbFake=fake;gXeFbBlcCtl=0x8abc0000;gXeFbBlcDuty=0x1234;gXeFbDpmsN=0;
    events.clear();writes.clear();calls.clear();nativeResult=ret;
    const auto value=fn(&f,req);
    return {field(&f,0x4284),gXeFbBlcCtl,gXeFbBlcDuty,gXeFbDpmsN,gXeFbFake,events,writes,calls,value};
}
int main(int argc,char **argv){
    assert(argc==2);stock=!strcmp(argv[1],"stock");admit=!strcmp(argv[1],"candidate");
    assert(stock || admit || !strcmp(argv[1],"disabled"));
    const unsigned requests[]={0,1,2,3,4,0xffffffffu};
    unsigned compared=0,nativeZero=0;
    for(unsigned fb=0;fb<3;++fb)for(unsigned cur=0;cur<4;++cur)for(unsigned req:requests)
    for(bool fake:{false,true})for(IOReturn ret:{0u,0xe00002bcu}){
        const auto old=run(Gen11::baseline,fb,cur,req,fake,ret);
        const auto now=run(Gen11::wrapSetFramebufferPowerState,fb,cur,req,fake,ret);
        if(admit && !stock && fb==0 && cur<=2 && req==0){
            assert(now.calls.size()==1 && now.writes.empty() && !now.fake && now.result==ret);
            const auto &call=now.calls[0];
            assert(call[0]==0 && call[1]==(fake && cur<2?2:cur) && call[2]==0 && call[3]==0);
            assert(now.power==0);++nativeZero;
        }else{assert(now==old);++compared;}
    }
    // Observed early return: preserve the whole Doze->Wake sequence, not just
    // a decision function. Then hand a pending shadow Doze to native Sleep0.
    Frame f;field(&f,0x1dc)=0;field(&f,0x4284)=2;field(&f,0x49e0)=2;
    gXeFbFake=false;gXeFbDpmsN=0;events.clear();writes.clear();calls.clear();nativeResult=0;
    assert(Gen11::wrapSetFramebufferPowerState(&f,1)==0);
    assert(Gen11::wrapSetFramebufferPowerState(&f,2)==0);
    if(!stock){assert((events==std::vector<uint64_t>{50,2,1,53,1,1,50,1,2,55,2,2}));assert(calls.empty());}
    events.clear();writes.clear();calls.clear();
    assert(Gen11::wrapSetFramebufferPowerState(&f,1)==0);
    assert(Gen11::wrapSetFramebufferPowerState(&f,0)==0);
    if(admit){assert(calls.size()==1 && calls[0][1]==2 && calls[0][2]==0 && calls[0][3]==0);}
    else if(!stock){assert(calls.empty() && gXeFbFake && field(&f,0x4284)==0);}
    calls.clear();assert(Gen11::wrapSetFramebufferPowerState(&f,2)==0);
    if(admit){assert(calls.size()==1 && calls[0][1]==0 && calls[0][2]==2);}
    printf("{\"mode\":\"%s\",\"unchanged_cases\":%u,\"native_zero_cases\":%u,\"sequence_checks\":true,\"hardware_calls\":0}\n",argv[1],compared,nativeZero);
}
