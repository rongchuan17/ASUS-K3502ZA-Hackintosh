from pathlib import Path
s=Path('replay.cpp').read_text().split('static uint32_t seed=6;')[0]
s=s.replace('int changes=0;', 'int changes=0; unsigned attr=1;').replace('flags&1?0:1;', 'flags&1?0:attr;')
s+=r'''
int main(){
 for(unsigned a=1;a<4096;a+=2){
  for(unsigned mode=0;mode<3;mode++){
   Dev d;dev=&d;d.attr=a;epochNow=5;gRecResets=0;
   d.pages[1][1]=d.pages[2][1]=0x11081019;
   asusSlotCtx={};asusSlotCtx.calls=32;
   memset(slot2Stats,0,sizeof(slot2Stats));
   slotProof=mode==0?0:(uint64_t(mode==1?4:5)<<32)|0x2300001;
   B(&d);
   assert(d.flush==1 && slot2Stats[mode]==1 && slot2Stats[a==1?7:5]==1);
   assert(slot2Stats[8]==(a|(3<<16)) && bool(slotProof)==(a==1));
   B(&d);
   assert(d.flush==(a==1?1:2) && !d.current);
  }
 }
 puts("6144 two-call attribute and proof sequences PASS");
}
'''
Path('flags.cpp').write_text(s)
