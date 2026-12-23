#include <cstdint>
#include <cassert>
#include <vector>
using mach_vm_address_t=uintptr_t;using IOReturn=uint32_t;
std::vector<int> calls;bool siteMatches=true,apply=true;int owner=1;
struct AsusCursorLinearContextV10 {void *controller,*framebuffer;uint32_t meta[24];};
int IOThreadSelf(){return owner;}int gAsusCursorOwnerV10=1;
AsusCursorLinearContextV10 *gAsusCursorContextV10;
template<class T>T getMember(void*,int){return 0;}
struct NGreen{static NGreen *callback;uint64_t mappedMMIOLengthForCursorDiagV9(){return 0x1000000;}uint32_t readReg32(uint32_t r){int n=r==0x70080?10:r==0x70084?11:12;calls.push_back(n);return n;}};NGreen cb;NGreen *NGreen::callback=&cb;
void asusCursorWriteLinearV10(AsusCursorLinearContextV10 &c){calls.push_back(1);c.meta[7]=apply?1:2;}
IOReturn native(void*,void*,int x,int y,bool visible,bool changed){assert(x==4&&y==5&&visible);calls.push_back(3);return 42;}
mach_vm_address_t gAsusCursorStateOriginalV10=(uintptr_t)native;
static IOReturn asusCursorStateV10(void *controller,void *framebuffer,int x,int y,bool visible,bool changed) {
    // Check owner BEFORE dereferencing the stack context; only its owning thread
    // can use it, and the exact verified call site excludes pointer-move calls.
    if (IOThreadSelf()==gAsusCursorOwnerV10 &&
        siteMatches) {
        auto *c=gAsusCursorContextV10;
        if (c && c->controller==controller && c->framebuffer==framebuffer) {
            auto *cb=NGreen::callback;
            const bool observe=cb && getMember<uint32_t>(framebuffer,0x1dc)==0 && cb->mappedMMIOLengthForCursorDiagV9()>=0x700b0;
            if (observe) {
                c->meta[17]=cb->readReg32(0x70080);
                c->meta[18]=cb->readReg32(0x70084);
                c->meta[19]=cb->readReg32(0x700ac);
            }
            asusCursorWriteLinearV10(*c);
            using State=IOReturn (*)(void *,void *,int,int,bool,bool);
            const IOReturn result=reinterpret_cast<State>(gAsusCursorStateOriginalV10)(controller,framebuffer,x,y,visible,changed);
            if (observe) {
                c->meta[20]=cb->readReg32(0x70080);
                c->meta[21]=cb->readReg32(0x70084);
                c->meta[22]=cb->readReg32(0x700ac);
                c->meta[23]=(visible ? 1u : 0u)|(changed ? 2u : 0u);
                c->meta[16]=12;
            }
            return result;
        }
    }
    using State=IOReturn (*)(void *,void *,int,int,bool,bool);
    return reinterpret_cast<State>(gAsusCursorStateOriginalV10)(controller,framebuffer,x,y,visible,changed);
}


int main(){AsusCursorLinearContextV10 c{};c.controller=(void*)1;c.framebuffer=(void*)2;gAsusCursorContextV10=&c;
auto run=[&](bool changed){calls.clear();assert(asusCursorStateV10((void*)1,(void*)2,4,5,true,changed)==42);};
run(true);assert((calls==std::vector<int>{10,11,12,1,3,10,11,12}));assert(c.meta[16]==12&&c.meta[23]==3);
run(false);assert(c.meta[23]==1);assert((calls==std::vector<int>{10,11,12,1,3,10,11,12}));
owner=2;run(true);assert((calls==std::vector<int>{3}));owner=1;
siteMatches=false;run(true);assert((calls==std::vector<int>{3}));siteMatches=true;
NGreen::callback=nullptr;run(true);assert((calls==std::vector<int>{1,3}));NGreen::callback=&cb;
gAsusCursorContextV10=nullptr;run(true);assert((calls==std::vector<int>{3}));}
