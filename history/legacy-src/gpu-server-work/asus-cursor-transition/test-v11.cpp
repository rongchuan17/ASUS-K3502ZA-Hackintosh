#include <cstdint>
#include <cassert>
#include <vector>
using mach_vm_address_t=uintptr_t;using IOReturn=uint32_t;
struct AsusCursorLinearContextV10 {void *controller,*framebuffer;uint32_t meta[24];};
std::vector<int> calls;int owner=1;bool siteMatches=true;bool apply=true;
int IOThreadSelf(){return owner;} int gAsusCursorOwnerV10=1;
AsusCursorLinearContextV10 *gAsusCursorContextV10;
void asusCursorWriteLinearV10(AsusCursorLinearContextV10 &c){calls.push_back(1);c.meta[7]=apply?1:2;}
void fakeWait(void*,void*,uint32_t x){assert(x==0);calls.push_back(2);}
IOReturn native(void*,void*,int x,int y,bool visible,bool changed){assert(x==4&&y==5&&visible);calls.push_back(3);return 42;}
mach_vm_address_t gAsusCursorVBlankV11=(uintptr_t)fakeWait,gAsusCursorStateOriginalV10=(uintptr_t)native;
static IOReturn asusCursorStateV10(void *controller,void *framebuffer,int x,int y,bool visible,bool changed) {
    // Check owner BEFORE dereferencing the stack context; only its owning thread
    // can use it, and the exact verified call site excludes pointer-move calls.
    if (IOThreadSelf()==gAsusCursorOwnerV10 &&
        siteMatches) {
        auto *c=gAsusCursorContextV10;
        if (c && c->controller==controller && c->framebuffer==framebuffer) {
            asusCursorWriteLinearV10(*c);
            // V11: conversion/flush may outlast the native pre-upload blank.
            // Commit size-changing mode/base writes together during a fresh blank.
            // Never delay pointer-only updates or unsupported/rejected uploads.
            if (changed && c->meta[7]==1 && gAsusCursorVBlankV11) {
                using Wait = void (*)(void *, void *, uint32_t);
                reinterpret_cast<Wait>(gAsusCursorVBlankV11)(controller,framebuffer,0);
                c->meta[16]=11;
            }
        }
    }
    using State=IOReturn (*)(void *,void *,int,int,bool,bool);
    return reinterpret_cast<State>(gAsusCursorStateOriginalV10)(controller,framebuffer,x,y,visible,changed);
}


int main(){AsusCursorLinearContextV10 c{};c.controller=(void*)1;c.framebuffer=(void*)2;gAsusCursorContextV10=&c;
auto run=[&](bool changed){calls.clear();assert(asusCursorStateV10((void*)1,(void*)2,4,5,true,changed)==42);};
run(true);assert((calls==std::vector<int>{1,2,3}));assert(c.meta[16]==11);
run(false);assert((calls==std::vector<int>{1,3}));
apply=false;run(true);assert((calls==std::vector<int>{1,3}));apply=true;
owner=2;run(true);assert((calls==std::vector<int>{3}));owner=1;
siteMatches=false;run(true);assert((calls==std::vector<int>{3}));siteMatches=true;
gAsusCursorVBlankV11=0;run(true);assert((calls==std::vector<int>{1,3}));}
