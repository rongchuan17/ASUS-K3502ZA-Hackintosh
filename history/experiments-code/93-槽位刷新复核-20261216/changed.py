from pathlib import Path
s=Path('replay.cpp').read_text().split('static uint32_t seed=6;')[0]
s=s.replace('int changes=0;', 'int changes=0; int transition=0; bool flipped=false;')
s=s.replace('case GGTT_PTE_LO(0x19):return flags&1?0:1;', '''case GGTT_PTE_LO(0x19):
     if(++changes==transition)flipped=true;
     return flipped ? ((flags&1)?0:4097) : 1;''')
s=s.replace('++flush;}','++flush;if(flags&4)epochNow++;}')
s+=r'''
int main(){
 unsigned checked=0;
 for(int j=2;j<=6;++j)for(int mode=0;mode<3;mode++){
   Dev d;dev=&d;epochNow=5;gRecResets=0;d.transition=j;d.flags=mode==2?4:mode;
   d.pages[1][1]=d.pages[2][1]=0x11081019;
   asusSlotCtx={};asusSlotCtx.calls=32;
   slotProof=(5ULL<<32)|0x2300000;
   B(&d);
   assert(d.flipped && !d.current && d.regs[0]==1 && d.regs[1]==33);
   if(mode==0){
    assert(d.flush==1 && d.writes.size()==9 && asusSlotCtx.calls==33);
    assert(d.writes[3].second==4097);
   }else{
    assert(!slotProof && d.writes.empty() && asusSlotCtx.calls==32);
   }
   assert(d.flush<=1);checked++;
 }
 printf("%u late PTE, missing page and repeated epoch changes PASS\n",checked);
}
'''
Path('changed.cpp').write_text(s)
