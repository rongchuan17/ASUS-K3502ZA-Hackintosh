from pathlib import Path
import json
d=json.load(open('preflight.json'))['counters']
v=lambda k:d['bcs5-first-'+k]
assert [v(k) for k in 'reason slot entry before after incoming lo hi lastLo lastHi polls refreshed nativeType nativeId'.split()]==[5,5,5,5,5,6,0x3ff8018,12<<15,0x3ff8018,6<<15,0,1,24,6]
s=next(Path('..').glob('70-*/probe.cpp')).read_text()
s=s.replace('bool xeKptr(uintptr_t p){return p!=0;}', '''bool inject;
bool xeKptr(uintptr_t p){
 if(inject && p==(uintptr_t)ctx){put(page+0x44+slot*8,6u<<15);inject=false;}
 return p!=0;
}
struct P{unsigned engine,last,enter,complete;};
P q3Begin(...){return {};}
struct Stub{void extend(...){} void finish(...){} } q3,q4;
unsigned long long mach_absolute_time(){return 0;}
void q4Fault(unsigned,unsigned){}''')
s=s.replace('rawId=flags;','rawId=flags;inject=mode && id==6;').replace('rawId=0x60000180;', 'rawId=0x60000000|(id<<5);').replace('if(mode==2)put(ctx+0x7c,6u);','if(mode==2)put(ctx+0x7c,hi>>15);')
s=s.replace('if(mode==1)assert','if(id==6)assert(stats.first.polls==0 && stats.first.lastHi==(6u<<15) && stats.first.hi==(12u<<15));\n  if(mode==1)assert')
s=s.replace('puts("PASS");','''puts("historical PASS");
 for(unsigned k=0;k<2;k++)for(int m=0;m<=6;m++){
  if(k && m==5)continue;
  one(4,196633,67076096,5,67076120,393216,k,6,24,0x60000180,m);
 }
 puts("Q9 slot 5 PASS");''')
Path('probe.cpp').write_text(s)
