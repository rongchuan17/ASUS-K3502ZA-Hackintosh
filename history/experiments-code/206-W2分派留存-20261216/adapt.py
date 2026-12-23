from pathlib import Path
s=next(Path('..').glob('205-*/probe.cpp')).read_text()
s=s.replace('#include "dispatch.inc"','#include "mock.hpp"\n#include "dispatch.inc"')
s=s.replace('stats={};','''AsusB6::enabled=1;AsusB6::pending=0;
 memset(AsusB6::keys,0,sizeof(AsusB6::keys));
 AsusB6::buffer={0x36435342,1,88,0,{}};
 put(base+33*64,100u);
 stats={};''')
s=s.replace('++delivered;','put(base+33*64,101u);++delivered;')
s=s.replace(' assert(out[0]==rawType',''' if(stats.count){
  auto &b=AsusB6::buffer;auto &r=b.rows[0];
  assert(b.used==1 && r.seal==1 && !AsusB6::pending && r.sameOutput);
  assert(r.valid==3 && r.channel==33 && r.before==100 && r.after==100+delivered);
  assert(r.resynced==gCsbResyncN);
  assert(r.outcome==(!delivered?AsusB6::Refused:mode==3?AsusB6::PatchedWait:AsusB6::NativeReturned));
  if(id==6 && mode==1){auto *f=fopen("fixture.bin","wb");assert(f);assert(fwrite(&b,1,sizeof b,f)==sizeof b);fclose(f);}
 }else assert(!AsusB6::buffer.used);
 assert(out[0]==rawType''')
Path('probe.cpp').write_text(s)
