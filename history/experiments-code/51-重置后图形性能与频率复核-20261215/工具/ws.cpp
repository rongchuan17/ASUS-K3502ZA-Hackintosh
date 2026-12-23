#include <cassert>
#include <cstdio>
#include <initializer_list>
#include "../候选/kernel-v9bf2-ws1/source/ASUSWsRecovery.hpp"
int main(){
 using namespace ASUSWsRecovery;
 using GT=ASUSGtFreqPolicy::State;
 ASUSGtFreqPolicy::Config cfg{};
 GT a{},b{};State w{};
 constexpr uint64_t M=1000000, R=2000000000;
 for(uint32_t i=1;i<=100000;i++){
    uint64_t t=i*1000000ULL,live=i%700*10000ULL;
    auto x=ASUSGtFreqPolicy::selectAdaptiveFloorMhz(a,cfg,t,i/10,0,live);
    assert(x==select(w,b,cfg,t,i/10,0,live,t>60*M?t-60*M:0));
 }
 assert(w.holds==0 && !w.observed);
 assert(!retain(R,R-1,R+M)&&!retain(R,R,R)&&!retain(0,R,R+M));
 w.resetNs=R;
 assert(select(w,b,cfg,R,0,0,0,0)==1050 && w.observed==R);
 assert(select(w,b,cfg,R+49*M,0,0,0,R)==1050);
 assert(select(w,b,cfg,R+50*M,0,0,0,R)==1500);
 assert(select(w,b,cfg,R+200*M,1,0,0,R)==1500);
 assert(select(w,b,cfg,R+331*M,1,0,0,R)==1500);
 assert(select(w,b,cfg,R+400*M,1,0,0,R)==1500);
 assert(select(w,b,cfg,R+400*M+1,1,0,0,R)==600);
 assert(w.holds==4&&w.eligible==4);
 assert(select(w,b,cfg,R+410*M,1,0,0,0)==600);
 w.resetNs=R+500*M;
 assert(select(w,b,cfg,w.resetNs,1,0,0,R+450*M)==1050);
 assert(select(w,b,cfg,R+2000*M,1,0,0,0)==600);
 assert(!mhz(0)&&!mhz(~0u)&&!mhz(91u<<23)&&mhz(6u<<23)==100&&mhz(63u<<23)==1050&&mhz(90u<<23)==1500);
 for(int i=0;i<16;i++)assert(allowSample(i&1,i&2,i&4,i&8?1:2,R,R-100*M)==(i==11));
 assert(!allowSample(true,true,false,1,R,R-99*M));
 // Paired low-submit windows with an RCS job crossing the stale cutoff.
 GT old{},fresh{}; State after{};after.resetNs=R;
 for(unsigned ms : {0u,100u,200u,331u}) {
    uint64_t live=ms>250?0:ms*M;
    auto x=ASUSGtFreqPolicy::selectAdaptiveFloorMhz(old,cfg,R+ms*M,0,0,live);
    auto y=select(after,fresh,cfg,R+ms*M,0,0,live,R);
    assert(x==y);
 }
 auto x=ASUSGtFreqPolicy::selectAdaptiveFloorMhz(old,cfg,R+400*M,0,0,0);
 auto y=select(after,fresh,cfg,R+400*M,0,0,0,R);
 printf("Synthetic stagnant RCS at 400ms old=%u WS1=%u\n",x,y);
 assert(x==600 && y==1500);
 puts("WS1 pre-reset 100000 equivalent calls, two reset epochs, stale/idle/50..400ms, CAGF and sample gates OK");
}
