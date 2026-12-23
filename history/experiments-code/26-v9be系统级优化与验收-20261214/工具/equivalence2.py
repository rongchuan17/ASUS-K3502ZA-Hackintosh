from pathlib import Path
import subprocess as sp,re
o=Path(__file__).resolve().parents[1];e=o/'证据'
a=next((o.parent/'07-增量诊断').glob('20261214-v9bc-审计*'))/'kernel-v9bc/source'
b=o/'候选/kernel-v9be2/source'
files=lambda d:{x.relative_to(d):x.read_bytes() for x in d.rglob('*') if x.is_file()}
x,y=files(a),files(b)
assert x.keys()==y.keys()
changed=sorted(str(p) for p in x if x[p]!=y[p]);print(changed,flush=True)
assert set(changed)=={'ASUSBcsImageTrace.hpp','ASUSBcsTrace.hpp','ASUSRcsPriSched.hpp','kern_gen11.cpp'}
s=(b/'kern_gen11.cpp').read_text()
def part(start,end):
 i=s.index(start);return s[i:s.index(end,i)]
helpers=part('static inline void xeFwGracePublishBegin','static void xeFwGraceEnsureLock')
names=sorted(set(re.findall(r'__atomic_store_n\(&(\w+),',helpers)))
assert len(names)==11
fields=names+['gXeFwHoldNs[%d]'%i for i in range(3)]
source=r"""
#include <stdio.h>
#include <stdint.h>
#include <assert.h>
#include <array>
#include <random>
#include <vector>
#define ASUSRcsPriSched BC
#include "OLD/ASUSRcsPriSched.hpp"
#undef ASUSRcsPriSched
#include "ASUSRcsPriSched.hpp"
#include "ASUSBcsImageTrace.hpp"
#include "ASUSBcsTrace.hpp"
#include "ASUSFwGracePolicy.hpp"
using namespace ASUSFwGracePolicy;
static State gFwGraceState{};
static uint32_t NAMES;
static uint64_t gXeFwHoldNs[3];
HELPERS
std::array<uint64_t,14> snap(){return {VALUES};}
int checks=0;
void check(){auto got=snap(); xeFwGraceSyncAtomicStats(); assert(got==snap());++checks;}
int main() {
 std::mt19937_64 r(91863);
 long oldReads=0,newReads=0;
 int cases=0;
 for(int i=-67*8;i<200000;++i){
  uint8_t pr[64];bool seen[64]={};
  for(auto &p:pr)p=i<0?((i+536)/67%2?255:1):(r()%5==4?255:r()%4);
  uint64_t masks[]={0,1,0x8000000000000000ULL,~0ULL,3,0x8000000000000001ULL,0xf0000,0xAAAA};
  uint64_t m=i<0?masks[(i+536)/67]:r();
  int cursor=i<0?(i+536)%67-1:int(r()%69)-2;
  bool a=true,b=true;
  auto u=BC::pickNextPriorityBit(m,cursor,[&](int j){++oldReads;return pr[j];},&a);
  auto v=ASUSRcsPriSched::pickNextPriorityBit(m,cursor,[&](int j){assert(!seen[j]);seen[j]=true;++newReads;return pr[j];},&b);
  assert(u==v && a==b); ++cases;
 }
 printf("scheduling cases=%d oldReads=%ld newReads=%ld\n",cases,oldReads,newReads);
 ASUSBcsImageTrace::Buffer im{}; ASUSBcsTrace::Buffer<512> tr{};
 for(unsigned i=0;i<=514;i++){im.next=i;tr.next=i;assert(im.full()==(i>=16));assert(tr.full()==(i>=512));}
 std::vector<SubmitToken> ts;
 uint64_t nowNs=1;
 for(int i=0;i<200000;i++){
  nowNs+=r()%5000000;
  uint64_t graceNs=r()%7?15000000:0;
  uint32_t fwDom=1+r()%7,needWake=0,dropNow=0;uint64_t armDeadlineNs=0;
  if(r()%30==0){flushNow(gFwGraceState,nowNs);xeFwGraceSyncAtomicStats();}
  else if(r()%6==0){onTimerTick(gFwGraceState,nowNs,&dropNow,&armDeadlineNs);xeFwGraceSyncAtomicStats();}
  else if(ts.empty()||(ts.size()<16 && r()%2)){
   SubmitToken fwTok{};
   BEGIN
   check();ts.push_back(fwTok);
   if(needWake){
    if(r()%50==0){flushNow(gFwGraceState,nowNs);xeFwGraceSyncAtomicStats();}
    finishWake(gFwGraceState,fwTok,needWake,nowNs,graceNs,&dropNow);xeFwGraceSyncAtomicStats();
   }
  } else {
   int j=r()%ts.size();auto fwTok=ts[j];ts.erase(ts.begin()+j);uint64_t endGraceNs=graceNs;
   END
  }
  check();
 }
 printf("ForceWake checks=%d fields=14 stale=%u flushes=%u buffer boundaries=PASS\n",checks,gFwGraceState.staleWakeDrops,gFwGraceState.flushes);
}
"""
for key,value in [('OLD',str(a)),('NAMES',','.join(names)),('HELPERS',helpers),('VALUES',','.join(fields)),('BEGIN',part('ASUSFwGracePolicy::beginSubmit(gFwGraceState,','IOSimpleLockUnlockEnableInterrupt')),('END',part('ASUSFwGracePolicy::endSubmit(gFwGraceState,','IOSimpleLockUnlockEnableInterrupt'))]:
 source=source.replace(key,value)
p=e/'equivalence2.cpp';p.write_text(source)
sp.run(['/usr/bin/clang++','-std=c++17','-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all','-I',b,p,'-o',p.with_suffix('')],check=True)
sp.run([p.with_suffix('')],check=True)
