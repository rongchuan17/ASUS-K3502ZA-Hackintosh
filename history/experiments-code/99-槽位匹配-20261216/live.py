from pathlib import Path
s=Path('replay.cpp').read_text()
for a,b in [('flags&1?0:1;', 'flags&1?0:139;'),('flags&2?0:3;', 'flags&2?0:139;'),('0x2200000003ULL','0x220000008bULL'),('|0x2300000;', '|0xa300000;')]:
 assert s.count(a)==1,a
 s=s.replace(a,b)
Path('live.cpp').write_text(s)
t=s.split('static uint32_t seed=6;')[0]
t+=r'''
int main(){
 for(uint32_t e:{0U,1U,0xFFFFFFFFU})for(uint64_t p:{0x100000ULL,0x7ffffff000ULL})for(unsigned a:{1,139}){
  auto q=AsusSlot1::pack(e,p|a);
  assert((q>>32)==e && AsusSlot1::unpack(q)==(p|a));
 }
 for(unsigned a=0;a<4096;a++)for(unsigned b=0;b<4096;b++){
  assert(AsusSlot1::normal(0x2300000000ULL|a,0x2200000000ULL|b)==(a==1||(a==139&&b==139)));
 }
 for(int i=39;i<64;i++){
  assert(!AsusSlot1::normal((1ULL<<i)|0x230000008bULL,0x220000008bULL));
  assert(!AsusSlot1::normal(0x230000008bULL,(1ULL<<i)|0x220000008bULL));
 }
 Dev d;dev=&d;epochNow=5;gRecResets=0;
 d.pages[1][1]=d.pages[2][1]=0x11081019;
 slotProof=0;asusSlotCtx.calls=32;
 B(&d);assert(d.flush==1&&slot2Stats[7]==1&&slot2Stats[8]==0x8b008b);
 B(&d);assert(d.flush==1&&slot1Stats[AsusSlot1::Target]==1);
 slotProof=AsusSlot1::pack(5,0x2300000001ULL);
 B(&d);assert(d.flush==2&&slot2Stats[2]==1);
 ++epochNow;
 B(&d);assert(d.flush==3&&slot2Stats[1]==1);
 gRecResets=1;
 B(&d);assert(d.flush==4&&!d.current);
 puts("16777216 flag pairs, high bits, proof, remap, epoch and reset PASS");
}
'''
Path('matrix.cpp').write_text(t)
