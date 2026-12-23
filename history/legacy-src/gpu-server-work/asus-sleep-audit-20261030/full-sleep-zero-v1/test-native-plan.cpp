#include "ASUSFullSleepPlan.hpp"
#include <vector>
#include <fstream>
#include <iterator>
#include <assert.h>
#include <stdio.h>
int main(int argc,char **argv){
    assert(argc==2);std::ifstream f(argv[1],std::ios::binary);
    std::vector<uint8_t> b((std::istreambuf_iterator<char>(f)),{});assert(!b.empty());
    unsigned checks=0;assert(ASUSFullSleep::preflight(b.data(),b.size()));++checks;
    assert(!ASUSFullSleep::preflight(nullptr,b.size()));++checks;
    assert(!ASUSFullSleep::preflight(b.data(),0));++checks;
    assert(!ASUSFullSleep::preflight(b.data(),ASUSFbtDivide::TextBytes-1));++checks;
    for(unsigned off:{0x376b6,0x3771f,0x37727,0x376da,0x376e2,0x37705,0x37748,0x37769}){
        auto old=b[off];b[off]=0x90;assert(!ASUSFullSleep::preflight(b.data(),b.size()));b[off]=old;++checks;
        b[off+1]^=1;assert(!ASUSFullSleep::preflight(b.data(),b.size()));b[off+1]^=1;++checks;
    }
    unsigned at=32,uuid=0;for(unsigned i=0;i<ASUSDisplay13::u32(b.data()+16);++i){
        if(ASUSDisplay13::u32(b.data()+at)==0x1b)uuid=at+8;
        at+=ASUSDisplay13::u32(b.data()+at+4);
    }
    assert(uuid);b[uuid]^=1;assert(!ASUSFullSleep::preflight(b.data(),b.size()));++checks;
    printf("{\"native_plan_checks\":%u,\"passed\":true,\"hardware_calls\":0}\n",checks);
}
