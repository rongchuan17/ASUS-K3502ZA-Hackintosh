alignas(8) static uint8_t item[2][32],ct[2][256],other[32],ctOther[256];
static unsigned change,when,owner,bank,manual,early,nativeActive;

static void mutate(){
 switch(change) {
  case 0:break;
  case 1:put(item[1],0x18,678u);break;
  case 2:put(item[1],0x10,uint64_t(372));break;
  case 3:put(item[1],0x1c,9u);break;
  case 4:put(cs[1],0x1c40,uint64_t(26050));break;
  case 5:put(cs[1],0x38+16*(1-bank),uint64_t(other));break;
  case 6:put(item[1],8,0x1960u);break;
  case 7:put(item[1],0,uint64_t(ctOther));break;
  case 8:put(cs[1],0x30+16*(1-bank),uint64_t(0));break;
  case 9:put(cs[1],0x30+16*bank,uint64_t(other));break;
  case 10:cs[1][0x1c3c]=1;break;
  case 11:put(cs[1],0x1c04,3u);break;
  case 12:put(cs[1],0x30+16*(1-bank),uint64_t(other));break;
  case 13:put(cs[1],0x38+16*bank,uint64_t(other));break;
  case 14:put(item[1],0xc,4u);break;
 }
}
static void manualSubmit(void *ptr,uint32_t f){
 assert(ptr==cs[1] && f==0x80 && fw==1);
 ++manual;
}
static void native(void *s,uint32_t e,void*){
 assert(s==sched && fw==1 && e<2);
 put(cs[e],0x1c04,7u);
 uint32_t b;memcpy(&b,cs[e]+0x50,4);
 uint64_t el;memcpy(&el,cs[e]+0x30+16*b,8);
 if(!el){
  if(e==1)++early; // 3a3c8
 }else{
  if(e==1)++nativeActive;
  if(cs[e][0x1c3c])put(cs[e],0x50,1u-b);
  cs[e][0x1c3c]=0; // 3a511, 3a87d
 }
 if(e==1 && when==1)mutate();
}
static bool asusBcsOriginalReset(void*,void *ctx){
 if(when==0)mutate();
 reg[(owner?0x2080:0x1a080)/4]=0;
 xeRecProc(sched,owner,ctx);
 return true;
}
static void setup(unsigned own,unsigned n,unsigned phase,unsigned variant,bool active){
 owner=own;bank=n;when=phase;change=variant;
 manual=early=nativeActive=0;reads=0;failAt=-1;
 init(own?0:2);
 gRecPendFixOn=1;gOrgCs5Submit=(uint64_t)manualSubmit;
 memset(item,0,sizeof(item));memset(ct,0,sizeof(ct));put(other,0,uint64_t(ctOther));ctOther[0xc9]=0;
 for(unsigned i=0;i<2;i++){
  memset(cs[i]+0x30,0,32);put(cs[i],0x50,bank);put(cs[i],0x1c40,uint64_t(26049));
  put(cs[i],0x1c04,5u);
  put(item[i],0,uint64_t(ct[i]));put(item[i],8,0x1968u);
  put(item[i],0x10,uint64_t(371));put(item[i],0x18,677u);put(item[i],0x1c,1u);
  bool pending=i==1&&!active;
  put(cs[i],0x30+16*(pending?1-bank:bank),uint64_t(item[i]));
  cs[i][0x1c3c]=pending?0:1;
 }
}
int main(){
 FILE *in=fopen("tmp/fixture","rb");assert(in);
 assert(fread(&rec,384,1,in)==1&&rec.own==1&&rec.sib==0);
 assert(fread(tables[0],32*36,1,in)==1&&fread(tables[1],4*36,1,in)==1);fclose(in);
 unsigned changed=0,valid=0,tests=0;
 for(unsigned own:{0u,1u})for(unsigned n:{0u,1u})for(unsigned phase:{0u,1u}){
  for(unsigned v=0;v<=14;v++){
   setup(own,n,phase,v,false);
   assert(xeRecResetGraphicsEngine(ring,ct[own])&&!fw&&!gCcsOrderGate.owner);
   assert(manual<=1);
   bool unchanged=v==0||(v==11&&phase==0);
   if(unchanged){assert(manual==1&&early==1);++valid;}
   else if(manual){++changed;assert(OLD);}
   assert(ct[1][0xc9]==manual && !ctOther[0xc9]);
   if(!own&&!n)printf("phase=%u variant=%u nativeEarly=%u manual=%u\n",phase,v,early,manual);
   ++tests;
  }
  setup(own,n,phase,0,true);assert(xeRecResetGraphicsEngine(ring,ct[own]));
  assert(nativeActive==1&&!manual&&!early&&!ct[1][0xc9]&&!fw);++tests;
 }
 printf("outer tests=%u valid_replayed=%u changed_replayed=%u\n",tests,valid,changed);
 assert(valid==12 && changed==(OLD?52:0));
 // Distinguish a failed sibling readback from a legitimate delayed write.
 for (unsigned n:{0u,1u}){
  setup(0,n,1,0,false);badHws=true;
  assert(xeRecResetGraphicsEngine(ring,ct[0])&&!fw&&early==1);
  assert(ASUSGpuResetDiag::buffer.records[0].reserved==ASUSCcsRestoreCheck::Mismatch);
  assert(manual==unsigned(OLD));badHws=false;
  setup(1,n,1,0,false);put(eng,0xa4,4u);
  assert(xeRecResetGraphicsEngine(ring,ct[1])&&!fw&&early==1);
  assert(manual==unsigned(OLD));
 }
 printf("HWS mismatch and kick + sibling loss: %d/4 manual\n",OLD?4:0);
 if(!OLD){
  unsigned blocked=0,transient=0;
  sfw(acc,true,7); // Direct helper tests hold the same reference as the outer wrapper.
  for (unsigned n:{0u,1u}){
   setup(1,n,1,0,false);
   auto pre=xeRecCapturePreReset(acc,1);
   assert(pre.valid);
   const int preReads=reads;
   put(cs[1],0x1c04,7u);reads=0;
   assert(xeRecResubmitPendingIfDropped(acc,1,pre)&&manual==1);
   const int postReads=reads;
   for(int i=1;i<=preReads+postReads;i++){
    setup(1,n,1,0,false);failAt=i;
    auto before=xeRecCapturePreReset(acc,1);
    put(cs[1],0x1c04,7u);
    assert(!xeRecResubmitPendingIfDropped(acc,1,before));
    assert(!manual&&!ct[1][0xc9]);++blocked;
   }
   for(unsigned bit=0;bit<256;++bit){
    setup(1,n,1,0,false);auto before=xeRecCapturePreReset(acc,1);
    put(cs[1],0x1c04,7u);item[1][bit/8]^=uint8_t(1u<<(bit%8));
    assert(!xeRecResubmitPendingIfDropped(acc,1,before));
    assert(!manual&&!ct[1][0xc9]);
   }
   for(unsigned m=1;m<16;m++){
    setup(1,n,1,0,false);auto before=xeRecCapturePreReset(acc,1);
    put(cs[1],0x1c04,7u);elMask=m;elIndex=1+2*(1-n);slotReads=0;
    bool ok=xeRecResubmitPendingIfDropped(acc,1,before);elMask=0;
    if(ok){printf("transient EL1 admitted: bank=%u mask=%u\n",n,m);++transient;}
    assert(manual==unsigned(ok) && ct[1][0xc9]==manual);
   }
   setup(1,n,1,0,false);
   put(cs[1],0x38+16*(1-n),uint64_t(other));
   auto paired=xeRecCapturePreReset(acc,1);
   assert(!paired.valid);
  }
  sfw(acc,false,7);assert(!fw);
  printf("transient EL1 accepted=%u/30\n",transient);
  assert(!transient);
  printf("PASS fault reads=%u, 512 single-bit item changes, two stable EL1 pairs refused\n",blocked);
 }
}
