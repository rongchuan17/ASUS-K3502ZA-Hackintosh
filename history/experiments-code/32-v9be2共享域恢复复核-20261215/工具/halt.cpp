#include <cassert>
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include "ASUSRcsResetWa.hpp"
using namespace ASUSRcsResetWa;
int main(int argc, char **argv) {
    assert(argc == 4);
    const unsigned h=std::strtoul(argv[1],nullptr,0),t=std::strtoul(argv[2],nullptr,0),ip=std::strtoul(argv[3],nullptr,0);
    assert(t-h==264 && ip==0x61040001u);
    int runs=0;
    for (unsigned ctl: {0u,1u}) for (unsigned fsm: {0u,16u})
    for (unsigned settle=0;settle<=101;settle++) for (unsigned unknown:{0u,1u}) {
        Diag801Record rec{};
        unsigned delayed=0,writes=0;
        auto rd=[&](uint32_t reg)->uint32_t {
            if (reg==0x2034u)return h;
            if (reg==0x2030u)return t;
            if (reg==0x2068u)return ip;
            if (reg==0x2200u)return fsm;
            if (reg==0x20d0u)return ctl;
            if (reg==0x209cu&&writes) return unknown?UINT32_MAX:(delayed>=10u*settle?0x200u:0u);
            return 0;
        };
        auto wr=[&](uint32_t,uint32_t) {++writes;};
        bool full=true,wa=false,idle=false;
        inspectAndPrepareReset(rd,wr,[&](uint32_t us){delayed+=us;},1,true,rec,&full,&wa,&idle);
        assert(!full && wa && writes==2 && delayed==(unknown?1000u:std::min(1000u,10u*settle)));
        assert(idle==(!unknown&&settle<=100u));
        ++runs;
    }
    printf("PASS head=%u tail=%u cases=%d last_valid_us=1000\n",h,t,runs);
}
