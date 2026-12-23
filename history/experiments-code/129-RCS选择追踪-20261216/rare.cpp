#include <cassert>
#include <vector>
#include <cstring>
#include <thread>
#include <cstdio>
#include "ASUSCsbSemWaitFix.hpp"
#include "AsusQ4.hpp"
static unsigned observed=0,which=0;
static void record(unsigned eng,unsigned reason) {assert(!observed);observed=reason;which=eng;}
void testCsbSemWaitFixCcs40() {
    using namespace ASUSCsbSemWaitFix;
    // Build synthetic kernel structures matching offsets in ASUSCsbSemWaitFix.hpp
    std::vector<uint8_t> cs(0x2000, 0), acc(0x2000, 0), desc(0x40, 0), el0(0x40, 0);
    std::vector<uint8_t> ctx(0x200, 0), buf(0x100, 0), img(0x2000, 0);
    std::vector<uint8_t> channel(0x40, 0), ktask(0x400, 0), stampBuf(0x100, 0);
    std::vector<uint8_t> stampBase(0x100 * 64u, 0);

    auto writePtr = [](std::vector<uint8_t> &v, size_t off, const void *p) {
        uint64_t u = reinterpret_cast<uint64_t>(p);
        std::memcpy(&v[off], &u, sizeof(u));
    };

    desc[0] = 1u; // CCS0 engine
    writePtr(cs, 0x10u, acc.data());
    writePtr(cs, 0x28u, desc.data());
    *reinterpret_cast<uint32_t *>(&cs[0x50u]) = 0u;
    writePtr(cs, 0x30u, el0.data());
    writePtr(el0, 0x0u, ctx.data());
    *reinterpret_cast<uint32_t *>(&el0[0x08u]) = 0x200u; // el0Tail fixed at 0x200
    *reinterpret_cast<uint32_t *>(&ctx[0x7cu]) = 42u;
    writePtr(ctx, 0x98u, buf.data());
    writePtr(ctx, 0xb8u, channel.data());
    *reinterpret_cast<uint32_t *>(&channel[0x20u]) = 28u;
    writePtr(acc, 0x150u, ktask.data());
    writePtr(ktask, 0x288u, stampBuf.data());
    writePtr(stampBuf, 0x38u, stampBase.data());

    *reinterpret_cast<uint64_t *>(&buf[0x20u]) = 0x2000u;
    writePtr(buf, 0x38u, img.data());
    *reinterpret_cast<uint32_t *>(&img[0x1010u]) = 0x1a034u; // CCS HEAD reg
    *reinterpret_cast<uint32_t *>(&img[0x1018u]) = 0x1a030u; // CCS TAIL reg
    *reinterpret_cast<uint32_t *>(&img[0x1014u]) = 0x100u;   // stuck HEAD

    // Wait slot for ch 28 wants ch 32 stamp 10; ch 32 already at stamp 20 (alreadySignaled)
    *reinterpret_cast<uint32_t *>(&stampBase[(0x40u + 28u) * 64u]) = 10u;
    *reinterpret_cast<uint16_t *>(&stampBase[(0x40u + 28u) * 64u + 4u]) = 32u;
    *reinterpret_cast<uint32_t *>(&stampBase[32u * 64u]) = 20u;

    State state{};
    uint32_t e[2] = {0x03ff8018u, 0x00030000u}; // A2I without bit 7
    uint32_t patched[2] = {};
    auto isKptr = [](uint64_t p) { return p != 0u; };
    auto noDelay = [](uint32_t) {};
    for(unsigned eng=0;eng<6;eng++) for(unsigned reason=0;reason<=8;reason++){
        desc[0]=eng;
        const auto base=engineBaseForType(eng);
        *reinterpret_cast<uint32_t *>(&img[0x1010])=base+0x34;
        *reinterpret_cast<uint32_t *>(&img[0x1018])=base+0x30;
        writePtr(ctx,0xb8,reason==1?nullptr:channel.data());
        *reinterpret_cast<uint32_t *>(&channel[0x20])=reason==2?64:28;
        writePtr(acc,0x150,reason==3?nullptr:ktask.data());
        writePtr(ktask,0x288,reason==4?nullptr:stampBuf.data());
        writePtr(stampBuf,0x38,reason==5?nullptr:stampBase.data());
        *reinterpret_cast<uint32_t *>(&stampBase[(0x40+28)*64])=reason==6?0:10;
        *reinterpret_cast<uint16_t *>(&stampBase[(0x40+28)*64+4])=reason==7?64:reason==8?28:32;
        State plain{},trace{};
        observed=0;which=99;
        uint32_t prev[2]={};patched[0]=patched[1]=0;
        auto a=inspectAndPatchActiveToIdle(cs.data(),e,prev,plain,isKptr,noDelay);
        auto b=inspectAndPatchActiveToIdle(cs.data(),e,patched,trace,isKptr,noDelay,record);
        assert(a==b&&!memcmp(&plain,&trace,sizeof trace)&&!memcmp(prev,patched,sizeof prev));
        assert(observed==reason&&(!reason||which==eng));
        if(reason)assert(a==Action::PassThrough&&trace.stats.invalidWaitSlotCount==1);
    }
}
int main(){
 testCsbSemWaitFixCcs40();
 AsusQ4::Trace t{};
 t.extend(0,1,16383000,true);t.extend(1,0,17000000,true);
 t.extend(2,1,17000000,false);t.extend(3,1,17000000,true);
 t.extend(0,3,1,true);assert(!t.longCount);
 t.extend(2,1,16383001,true);assert(t.longCount==1&&((t.longRing[0]>>2)&4194303)==16383);
 t.extend(1,1,5000000000ULL,true);assert(((t.longRing[1]>>2)&4194303)==4194303);
 t.fault(5,10,12345000,65537);assert(t.faultRing[0]==((12345ULL<<23)|(1<<7)|80|5));
 t.fault(6,1,100,1);t.fault(1,11,100,1);assert(t.faults==1);
 std::thread workers[4];
 for(unsigned i=0;i<4;i++)workers[i]=std::thread([i,&t]{
  for(uint64_t j=0;j<25000;j++){t.extend(i%3,j+1,j+32000001,true);t.fault(i,i+1,j*1000,j);}
 });
 for(auto& w:workers)w.join();
 uint64_t v[642]={};t.snapshot(v);assert(v[0]==100001&&v[129]==100002);
 for(unsigned j=1;j<=128;j++)assert((v[j]&7)+1==((v[j]>>3)&15));
 for(unsigned j=130;j<642;j++)assert(((v[j]>>2)&4194303)==32000);
 puts("48 CSB decisions, Q4 bounds, 200000 concurrent records PASS");
}
