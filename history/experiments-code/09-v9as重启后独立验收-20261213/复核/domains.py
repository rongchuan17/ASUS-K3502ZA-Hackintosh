"""Use the candidate host fixture's millisecond clock, override reads with persistent invalid samples."""
from pathlib import Path
import re,sys,subprocess
p=Path(__file__).resolve().parent
s=p.parents[1]/'07-增量诊断/20261213-v24-四项核心与性能修复候选/kernel-v9as/source'
z=Path(sys.argv[1])
k=(s/'kern_gen11.cpp').read_text()
h=(s/'kern_gen11.hpp').read_text()
def block(src,mark,end):
 i=src.index(mark)
 return src[i:src.index(end,i)+len(end)]
mock=(p/'host.py').read_text().split('runtime_ack_code = (')[1].split('r"""')[1].split('"""')[0].replace('int framecont = 0;', 'int framecont = 0; unsigned readReg32(unsigned){return UINT32_MAX;}')
mock+='\n'.join(re.findall(r'constexpr (?:uint32_t|unsigned) FORCEWAKE_[A-Z0-9_]+ = .*?;',h))+'\n'
for name in ['pollRegisterDeadline','forceWakeWaitAckFallbackDeadline']:
 mock+=block(k,'bool Gen11::'+name+'(','\n}\n').replace('Gen11::','')
mock+=block(h,'enum FORCEWAKE_DOM_BITS','\n};')
assert block(k,'static const FwMediaEngine fwMediaEngines[]','\n};').count('FORCEWAKE_ACK_MEDIA_')==2
mock+="""
namespace NGreen{static C*callback=&c;}
#define asusWakeSourceEvent(...) ((void)0)
#define xeEv(...) ((void)0)
void IOPause(unsigned){}
void absolutetime_to_nanoseconds(uint64_t t,uint64_t*n){*n=t*1000000;}
uint32_t gFwAckPending,gFwAckFallbacks,gFwAckMaxWaitUs,gFwAckTimeouts;
struct Eng{unsigned req,ack;};Eng fwMediaEngines[]={{1,2},{3,4}};
unsigned fwReqReg(unsigned x){return x;}unsigned fwAckReg(unsigned x){return x;}
void dispatch(unsigned dom){
uint32_t ctx=1,mask=2,ack_exp=2,wr=0,fwAckReused=0;bool fwJaEscrito=true;
"""
mock+=block(k,'auto waitDomainAck =','// V61: silenced')
mock+=r"""
}
int main(){
 mode=1;
 for (unsigned d=1;d<=7;d++){
  simNowMs=0;gFwAckTimeouts=0;gFwAckMaxWaitUs=0;
  dispatch(d);
  printf("mask=%u targets_timed_out=%u simulated_ms=%llu reported_max_us=%u\n",d,gFwAckTimeouts,simNowMs,gFwAckMaxWaitUs);
  assert(gFwAckTimeouts==((d&1)+(d&2)+(d>>2)));
  assert(simNowMs>=50*gFwAckTimeouts && simNowMs<=52*gFwAckTimeouts);
 }
}
"""
(z/'domains.cpp').write_text(mock)
subprocess.run(['clang++','-std=c++17','-fsanitize=address,undefined','-fno-sanitize-recover=all','-I'+str(s),str(z/'domains.cpp'),'-o',str(z/'domains')],check=True)
subprocess.run([z/'domains'],check=True)
