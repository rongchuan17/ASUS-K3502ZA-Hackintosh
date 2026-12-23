from pathlib import Path
import subprocess as sp,tempfile,statistics as st,os
w=Path(__file__).resolve().parents[1];os.chdir(w)
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp)
 src=next(w.glob('候选/*/source'))
 for flags in [['-O2'],['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all']]:
  sp.run(['clang++','-std=c++17',*flags,'-I',src,'工具/history.cpp','-o',d/'history'],check=True)
  with open('证据/history.tsv') as f:sp.run([d/'history'],stdin=f,check=True)
 s=Path('工具/test.py').read_text().split('with tempfile.TemporaryDirectory()')[0]
 cfg={'__file__':str(w/'工具/test.py')}
 exec(s,cfg)
 b=cfg['cpp'].split('int main(){')[0]+r"""
#include <time.h>
#include <initializer_list>
static volatile unsigned sink;
int main(){
 alignas(16) uint8_t cs[0x100]={},acc[0x1200]={},desc[64]={};
 alignas(16) uint32_t hws[64]={};
 *reinterpret_cast<uint8_t**>(cs+0x10)=acc;
 *reinterpret_cast<uint8_t**>(cs+0x28)=desc;
 *reinterpret_cast<uint32_t**>(cs+0x68)=hws;
 for(unsigned en:{0,2}){
  desc[0]=engine=en;hws[16]=en?0x60019:0x60001;hws[17]=0x3ff8000;
  hws[18]=en?0x3ff8018:0x3ff8000;hws[19]=0x60000;hws[47]=1;
  for(unsigned i=0;i<24;i++)for(unsigned k=0;k<2;k++){
    auto fn=(i+k)%2?candidate::xeCsbDetail:previous::xeCsbDetail;
    unsigned idx=1,out[2]={};calls=0;
    auto t=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID);
    for(unsigned j=0;j<400000;j++){fn(cs,out,&idx);sink+=out[1];}
    auto dt=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID)-t;
    assert(calls==400000 && !delays);
    if(i>=4)printf("%u %u %u %.5f\n",en,i,(i+k)%2,dt/400000.);
  }
 }
}
"""
 (d/'bench.cpp').write_text(b)
 sp.run(['clang++','-std=c++17','-Wno-multichar','-O2','-I',src,d/'bench.cpp','-o',d/'bench'],check=True)
 log=sp.check_output([d/'bench'],text=True)
 (w/'证据/bench.tsv').write_text(log)
 for e in '02':
  data={(i,v):float(t) for en,i,v,t in map(str.split,log.splitlines()) if en==e}
  a,b=[[data[str(i),v] for i in range(4,24)] for v in '01']
  print('engine',e,'CSB1/CSB3 CPU ns per call, median',st.median(a),st.median(b),'paired median delta',st.median(y-x for x,y in zip(a,b)))
