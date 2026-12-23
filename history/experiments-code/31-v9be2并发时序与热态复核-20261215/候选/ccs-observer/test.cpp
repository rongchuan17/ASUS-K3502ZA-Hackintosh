#include "ASUSCcsTimeoutObservation.hpp"
#include <cassert>
#include <cstdio>
using namespace ASUSCcsTimeoutObservation;
struct Stamp { uint64_t machine=1, scheduler=2; uint32_t valid=12,submitted=54061,returned=54053; };
struct Context { uint64_t object=0; };
struct Active { uint32_t valid=1; uint64_t scheduler=2; Context first,second; };
struct R { uint32_t index=28; Stamp before,after; uint64_t result=0; uint32_t activeCalls=1; Active active; };
int main() {
 unsigned count=0;
 for (unsigned i=0;i<64;i++) for (unsigned j=0;j<16;j++) {
    State x{}; R r; r.index=i; r.after.valid=j;
    observe(x,r); assert(!x.repeated);
    observe(x,r);
    uint32_t bit=(i>=24 && i<=31)?(1u<<(i-24)):0;
    assert(x.seen==((j&12)==12?bit:0) && x.seen==x.repeated && x.seen==x.empty);
    assert(x.invalid==((j&12)==12?0:bit));count++;
 }
 R a; State s{};
 observe(s,a); R b=a; b.after.returned++; observe(s,b); observe(s,a); assert(!s.repeated);
 b=a; b.result=1; observe(s,b); observe(s,a); assert(!s.repeated);
 b=a; b.before.machine=b.after.machine=3; observe(s,b); assert(!s.repeated);
 b=a; b.before.returned=b.after.returned=54054; observe(s,b); observe(s,a); assert(!s.repeated);
 b=a; b.active.first.object=1; State t{}; observe(t,b); assert(!t.empty);
 b=a; b.active.valid=0; observe(t,b); assert(!t.empty);
 b=a; b.activeCalls=2; observe(t,b); assert(!t.empty);
 State u{}; a.before.returned=a.after.returned=0xffffffffu;
 a.before.submitted=a.after.submitted=1; observe(u,a); observe(u,a); assert(u.repeated==16);
 State v{}; a.before.submitted=a.after.submitted=0x7fffffffu; observe(v,a); assert(!v.seen);
 a.before.submitted=a.after.submitted=0xffffffffu; observe(v,a); assert(!v.seen);
 assert(count==1024); puts("PASS 1024 channel/validity combinations and transition checks");
}
