from pathlib import Path
import json,subprocess as sp,tempfile
w=Path(__file__).resolve().parents[1]
base=next(w.parent.glob('52-*'))
src=next(base.glob('候选/*/source'))
s=(src/'kern_gen11.cpp').read_text()
a=s.index('static uint64_t xeCsbDetail(void *that,')
b=s.index('// 复用已经读取的原始值',a)
template=(base/'工具/replay.cpp.in').read_text()
code=template.split('namespace original')[0]+s[a:b]+'return r;}\n'
rows=json.loads((w/'证据/reasons.json').read_text())
code+='static unsigned data[][7]={'+','.join('{'+','.join(map(str,r))+'}' for r in rows)+'};\n'
code+=r'''
int main(){
 alignas(16) uint8_t cs[0x100]={},acc[0x1200]={},desc[0x40]={};
 alignas(16) uint32_t hws[64]={};
 *reinterpret_cast<uint8_t**>(cs+0x10)=acc;
 *reinterpret_cast<uint8_t**>(cs+0x28)=desc;
 *reinterpret_cast<uint32_t**>(cs+0x68)=hws;
 desc[0]=engine=2;
 unsigned wrong=0,clean=0;
 for(auto &v:data){
  auto j=v[2];unsigned o=16+j*2,prev=16+((j+5)%6)*2;
  hws[prev]=v[0];hws[prev+1]=v[1];hws[47]=j;
  for(unsigned stale=0;stale<=1;stale++){
   hws[o]=stale?v[3]:v[5];hws[o+1]=stale?v[4]:v[6];
   calls=delays=0;target=hws+o+1;arrives=1;replacement=v[6];newLo=v[5];
   unsigned out[2]={};auto idx=j;
   assert(xeCsbDetail(cs,out,&idx)==17 && idx==j && calls==1 && delays==0);
   assert(((out[1]>>5)&2047)==(v[0]>>15));
   bool matches=out[0]==((v[5]&4)?0x888u:0x18u);
   if(stale){assert(!matches);wrong++;}else{assert(matches);clean++;}
  }
 }
 printf("CSB2 predecode: normal %u correct, forced same-ID old pair %u old reasons passed to mock decoder; zero delay. Does not test downstream handler.\n",clean,wrong);
}
'''
with tempfile.TemporaryDirectory() as d:
 f=Path(d)/'test.cpp';f.write_text(code)
 for flags in [['-O2'],['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all']]:
  sp.run(['clang++','-std=c++17',*flags,'-I',src,f,'-o',Path(d)/'test'],check=True)
  sp.run([Path(d)/'test'],check=True)
