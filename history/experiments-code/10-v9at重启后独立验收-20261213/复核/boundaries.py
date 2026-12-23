"""Driver policy tests on synthetic data, no device access."""
from pathlib import Path
import subprocess,sys,re
p=Path(__file__).resolve().parent
z=Path(sys.argv[1])
c=p.parents[1]/'07-增量诊断/20261213-v9at-独立验收深化修复候选'
s=c/'kernel-v9at/source'
k=(s/'kern_gen11.cpp').read_text()
kh=(s/'kern_gen11.hpp').read_text()
q=(c/'userland-v9mtlinitfix-v410/source/queue-candidate.m').read_text()
def block(src,mark,end):
 i=src.index(mark)
 return src[i:src.index(end,i)+len(end)]
def body(src,mark):return block(src,mark,'\n}\n')
def run(name,src):
 file=z/(name+'.cpp')
 file.write_text(src)
 subprocess.run(['clang++','-std=c++17','-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all','-I'+str(s),str(file),'-o',str(z/name)],check=True)
 subprocess.run([z/name],check=True)
fixture=(p/'host.py').read_text()
exec(fixture[fixture.index('constants ='):fixture.index('run_cpp("v9at multi-domain')])
mock=domains_code.split('int main()')[0].replace('simNowMs','nowUs').replace('nowUs + n;', 'nowUs + 1000*n;').replace('t * 1000000ull','t * 1000ull').replace('nowUs += 1;', 'nowUs += 7;').replace('if (simMode == 2','nowUs += 7; if (simMode == 2').replace('void IODelay(unsigned) {}','void IODelay(unsigned n) {nowUs+=n;}')
run('ack',mock+r"""
int main(){
 for(unsigned i=0;i<16;i++){
  simMode=2;fastAckMask=i;nowUs=0;gFwAckReqMaxWaitUs=gFwAckReqTimeouts=gFwAckTimeouts=gFwAckUnconfirmedTargets=0;
  dispatch(7);
  assert(gFwAckReqTimeouts==(i!=15) && gFwAckTimeouts==4-__builtin_popcount(i) && gFwAckUnconfirmedTargets==gFwAckTimeouts);
  printf("fastMask=%u timed_out=%u simulated_us=%llu slow_path_max_us=%u\n",i,gFwAckTimeouts,nowUs,gFwAckReqMaxWaitUs);
 }
}
""")
src=r"""
#include <cstdint>
#include <cstdio>
#include <cassert>
#include <cstring>
#include "ASUSResetPendingReplay.hpp"
using State=ASUSResetPendingReplay::State;
unsigned gRecPendReadFailSkips=0,gRecPendUnstableSkips=0;
bool restore=true,second=true;
namespace ASUSUiTimeoutDiag {
bool read(uint64_t,int,uint8_t&){return restore;}
}
State a={0,0,{0,0,1,0},1,1},b=a;
bool check(){
 int calls=0;
 auto readState=[&](State&out){out=calls?b:a;return ++calls==1 || second;};
"""
start=k.index('ASUSResetPendingReplay::State st1{}, st2{};')
src+=k[start:k.index('// Match native processGPUReset',start)]
src+=r"""
return true;
}
int main(){
 assert(check());
 second=false;assert(!check() && gRecPendReadFailSkips==1);
 second=true;restore=false;assert(!check() && gRecPendReadFailSkips==2);
 restore=true;b.pendingCtx=2;assert(!check() && gRecPendUnstableSkips==1);
 a.flag1c3c=1;second=false;assert(!check() && gRecPendReadFailSkips==2 && gRecPendUnstableSkips==1);
 printf("reset_gate stable=pass second_invalid=skip restore_read_failure=skip context_changed=skip ineligible_not_counted=pass readfail=%u unstable=%u\n",gRecPendReadFailSkips,gRecPendUnstableSkips);
}
"""
run('reset',src)
src=r"""
#include <cstdio>
#include <cstdint>
#include <cassert>
#include <cstddef>
bool diagPublishedOnce=false;uint64_t lastDiagVals[96]={};
struct Service{int calls=0; bool fail=true; bool setProperty(const char*,uint64_t,int){calls++;return !fail;}} service,*svc=&service;
void tick(uint32_t n){
"""
i=k.index('size_t slot = 0;',k.index('if (++pubTick >= 10)'))
src+=k[i:k.index('pub32("xe-',i)]
src+='''
pub32("a",n);pub64("b",0);
if(allPublished)diagPublishedOnce=true;
}
int main(){
 tick(0);assert(!diagPublishedOnce && service.calls==2);
 service.fail=false;tick(0);tick(0);assert(diagPublishedOnce && service.calls==4);
 service.fail=true;tick(1);assert(service.calls==5 && lastDiagVals[0]==0);
 service.fail=false;tick(1);tick(1);assert(service.calls==6 && lastDiagVals[0]==1);
 puts("publication failed_initial_and_update_retried=pass unchanged_ignored=pass");
}
'''
run('publication',src)
src=r"""
#include <cstdio>
#include <cstdint>
#include <cassert>
#include <cstring>
"""
src+='\n'.join(re.findall(r'^#define MQ_(?:Q_PROFILE_SLOTS|SHALLOW_WINDOW_NS) .*$',q,re.M))+'\n'
src+=q[q.rindex('typedef struct {',0,q.index('} QueuePaceProfile;')):q.index('// BCS rate guard state')]
src+=body(q,'static QueuePaceProfile *find_or_alloc_q_profile_locked(')+body(q,'static bool has_active_shallow_peer_locked(')
src+=r"""
int main(){
 int peer=1,self=2;auto *p=find_or_alloc_q_profile_locked(&peer,1);
 p->burst_hits=1000;
 for(int i=1;i<=2001;i++){
  p->last_seen_ns=p->last_shallow_ns=10000000000ull+i*10000000ull;p->shallow_hits++;
  bool active=has_active_shallow_peer_locked(&self,p->last_seen_ns);
  if(i==1||i==2000||i==2001)printf("profile prior_bursts=1000 shallow_now=%d active=%d\n",i,active);
  assert(active==(i>2000));
 }
 assert(!has_active_shallow_peer_locked(&self,p->last_seen_ns+250000001ull));
}
"""
run('profile',src)
