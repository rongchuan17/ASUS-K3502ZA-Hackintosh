from pathlib import Path
import re,subprocess
for v,path in [(4,next(Path('..').glob('64-*/候选/bcs/source'))),(5,Path('候选/bcs/source'))]:
 s=(path/'kern_gen11.cpp').read_text()
 a=s.index('size_t slot = 0;',s.index('static bool diagPublishedOnce'))
 b=s.index('auto pub64 =',a)
 c=s.index('auto &v=ASUSBcsVisibility::stats;',b)
 d=s.index('pub32("xe-rcs-q-empty',c)
 segment=s[b:s.index('if (allPublished) diagPublishedOnce',d)]
 names=re.findall(r'pub(?:32|64)\("([^"]+)"',segment)
 assert len(names)<320
 print('version',v,'total slots',len(names),'first snapshot overlays',names[names.index('xe-rcs-q-empty-probes'):][:3],flush=True)
 src='''#include "ASUSBcsVisibility.hpp"
#include <cassert>
#include <cstdio>
#include <map>
#include <string>
#define arrsize(a) (sizeof(a)/sizeof(*a))
struct Service{
 std::map<std::string,uint32_t> m;
 bool setProperty(const char *key,uint32_t val,int){m[key]=val;return true;}
};
int main(){
 Service service;auto *svc=&service;
 uint64_t lastDiagVals[320]={};
 bool diagPublishedOnce=false;
 for(unsigned t=0;t<3;t++){
  auto &st=ASUSBcsVisibility::stats;
  if(t==1){st.first.reason=4;st.first.slot=1;st.first.entry=1;st.state=2;}
''' +s[a:b]+'{'+s[c:d]+'''
  pub32("xe-rcs-q-empty-probes",t?11:4);
  assert(allPublished);
  diagPublishedOnce=true;
  printf("round %u slots %zu reason %u expected 4 after anomaly, empty %u expected 11 after anomaly\\n",t,slot,svc->m["KEY"],svc->m["xe-rcs-q-empty-probes"]);
  if(t==1)assert(svc->m["KEY"]==WANT);
  if(t)assert(svc->m["xe-rcs-q-empty-probes"]==11);
 }
}
'''.replace('KEY',f'xe-bcs{v}-first-reason').replace('WANT',str(0 if v==4 else 4))
 f=Path('证据/pub%d.cpp'%v)
 f.write_text(src)
 subprocess.run(['clang++','-std=c++17','-O2','-I'+str(path),str(f),'-o','证据/pub%d'%v],check=True)
 subprocess.run(['证据/pub%d'%v],check=True)
