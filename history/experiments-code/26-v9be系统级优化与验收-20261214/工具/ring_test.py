from pathlib import Path
import subprocess as sp
o=Path(__file__).resolve().parents[1];e=o/'证据';diag=o.parent/'07-增量诊断'
bc=next(diag.glob('20261214-v9bc-审计*/kernel-v9bc/source'))
be=o/'候选/kernel-v9be2/source'
test=next(diag.glob('20261211-1446-*/test_v9al_fixes.cpp')).read_text()
src=r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <random>
#define ASUSRcsPriSched BC
#include "ORIGINAL/ASUSRcsPriSched.hpp"
#undef ASUSRcsPriSched
#include "ASUSRcsPriSched.hpp"
MODEL
using namespace ASUSRcsPriSched;
static QueueSamples stats{};
static uint64_t eval(ExactRcsSched &s,bool old,int mode,FakeHwCtx *extra){
 uint64_t *tm[4]; int32_t *tc[4],*tcr[4];for(int i=0;i<4;i++){tm[i]=s.masks+i;tc[i]=s.cursors+i;tcr[i]=s.credits+i;}
 auto native=[&]()->uint64_t{
   if(mode==1)return 0;
   if(mode==2)s.chans[0].push(extra,4);
   return s.nativeEvalWorkQueues(0);
 };
 uint32_t a=0,b=0,c=0;
 if(old)return BC::evalRcsWorkQueuesSingleEl(&s.el0,&s.el1,tm,tc,tcr,s.maxCredits,s.chanPtrs,0,0,s.thr,16,native,&a,&b,&c);
 return evalRcsWorkQueuesSingleEl(&s.el0,&s.el1,tm,tc,tcr,s.maxCredits,s.chanPtrs,0,0,s.thr,16,native,&a,&b,&c,&stats);
}
int main(){
 auto old=std::make_unique<ExactRcsSched>();auto now=std::make_unique<ExactRcsSched>();
 auto &x=old->chans[0];auto &y=now->chans[0];FakeHwCtx a,b;a.init(0);b.init(0);
 auto reset=[&](int start){
  memset(&x,0,sizeof(x));*reinterpret_cast<uint64_t*>(x.mem+kChanHeadOff)=start;*reinterpret_cast<uint64_t*>(x.mem+kChanTailOff)=start;
  for(auto s:{old.get(),now.get()}){s->el0=s->el1=nullptr;s->masks[0]=1;s->credits[0]=s->maxCredits[0]=16;}
 };
 reset(511);x.push(&a,8);x.push(&a,0);x.push(&b,4);x.push(&a,0);y=x;
 eval(*old,true,1,&a);eval(*now,false,1,&a);
 printf("no progress, skipped prefix: original flags=0x0, bc=0x%x, be2=0x%x\n",x.itemFlags(2),y.itemFlags(2));
 assert(x.itemFlags(2)==4 && y.itemFlags(2)==0 && y.itemFlags(0)==0 && y.itemFlags(1)==4 && y.head()==511);
 reset(511);x.push(&a,0);y=x;eval(*old,true,2,&a);eval(*now,false,2,&a);
 printf("append genuine 0x4 at rollover: bc=0x%x be2=0x%x\n",x.itemFlags(0),y.itemFlags(0));
 assert(x.itemFlags(0)==0 && y.itemFlags(0)==4 && y.head()==1 && !now->el1);
 std::mt19937_64 r(149);
 for(int i=0;i<50000;i++){
   reset(i%512);int n=(i%19==0)?511:r()%40;
   for(int j=0;j<n;j++)x.push((r()%12||i%2)?&a:&b,(r()%5?0:8)|(r()%6?0:4)|1);
   y=x;
   auto u=eval(*old,true,0,&a),v=eval(*now,false,0,&a);
   assert(u==v && !old->el1 && !now->el1 && bool(old->el0)==bool(now->el0));
   assert(old->credits[0]==now->credits[0] && old->masks[0]==now->masks[0] && memcmp(x.mem,y.mem,sizeof(x.mem))==0);
 }
 printf("native model differential=50000 passed, EL1=0, empty=%u active=%u multi=%u stalled=%u pastTail=%u\n",stats.emptyProbes,stats.nonemptyCalls,stats.multipleQueued,stats.noProgress,stats.advancedPastSnapshot);
}
'''.replace('ORIGINAL',str(bc)).replace('MODEL',test[test.index('struct FakeChannel'):test.index('static void testRcsP1_2')])
p=e/'ring.cpp';p.write_text(src)
sp.run(['/usr/bin/clang++','-std=c++17','-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all','-I',be,p,'-o',p.with_suffix('')],check=True)
sp.run([p.with_suffix('')],check=True)
