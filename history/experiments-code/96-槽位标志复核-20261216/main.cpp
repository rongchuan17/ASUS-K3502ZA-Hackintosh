static uint32_t seed=6;
uint32_t rnd(){return seed=seed*1664525u+1013904223u;}
int main(){
 const uint32_t h[]={0x11081019,0xffffff,0x11001005,0,0xbfbfbf,0x11001003,0x11000005,~0u};
 unsigned saved=0;
 for(unsigned t=0;t<65536;t++){
  Dev a;epochNow=5;gRecResets=(t%37==0);
  a.flags=t%9==0?1:t%11==0?2:t%13==0?8:t%17==0?16:t%19==0?32:t%23==0?128:0;
  for(int i:{1,2}){
   for(int j=0;j<1024;j++){a.cpu[i][j]=rnd();a.pages[i][j]=rnd();}
   a.cpu[i][1]=h[rnd()>>29];a.pages[i][1]=h[rnd()>>29];
   a.dirty[i]=((uint64_t)rnd()<<32)|(rnd()&~1U)|((t>>i)&1);
  }
  Dev b=a;b.aperturePtr=b.temp;dev=&b;
  asusSlotCtx={};A(&a);auto ref=asusSlotCtx;
  asusSlotCtx={};asusSlotCtx.calls=t%29==0?31:32;
  slotProof=(uint64_t(t%31==0?4:5)<<32)|0x2300000;
  B(&b);
  assert(!a.current&&!b.current&&a.fence==b.fence&&a.regs[0]==b.regs[0]&&a.regs[1]==b.regs[1]);
  assert(!memcmp(a.pages,b.pages,sizeof(a.pages))&&!memcmp(a.dirty,b.dirty,sizeof(a.dirty)));
  assert(ref.repairs==asusSlotCtx.repairs&&ref.invalid==asusSlotCtx.invalid);
  if((ref.repairs||ref.invalid||gRecResets||(b.flags&128))&&a.flush!=b.flush){fprintf(stderr,"case %u flags %u flush %u %u epoch %u\n",t,b.flags,a.flush,b.flush,epochNow);abort();}
  if(a.flush>b.flush){saved++;assert(!ref.repairs&&!ref.invalid&&!b.flags);}
  if(a.writes!=b.writes){
   assert(b.writes.size()==2*a.writes.size());
   for(unsigned j=0;j<b.writes.size();j++)assert(b.writes[j]==a.writes[j%a.writes.size()]);
  }
 }
 assert(saved&&saved==slot1Stats[AsusSlot1::Target]);
 printf("65536 cases, avoided %u full flushes. bins:",saved);
 for(auto v:slot1Stats)printf(" %llu",v);
 puts("");
}
