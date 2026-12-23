from pathlib import Path
p=Path('tests/pending.cpp')
s=p.read_text().replace('static bool inSibling;','static bool badHws;')
s=s.replace('assert(valid==12 && (OLD?changed>0:changed==0));','''assert(valid==12 && changed==(OLD?52:0));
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
 printf("HWS mismatch and kick + sibling loss: %d/4 manual\\n",OLD?4:0);
 if(!OLD){
  unsigned blocked=0;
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
   setup(1,n,1,0,false);mutate();
   put(cs[1],0x38+16*(1-n),uint64_t(other));
   auto paired=xeRecCapturePreReset(acc,1);
   assert(!paired.valid);
  }
  printf("PASS fault reads=%u, 512 single-bit item changes, two stable EL1 pairs refused\\n",blocked);
 }''')
s=s.replace('static bool badHws;','')
p.write_text(s)
p=Path('tests/pending.py')
s=p.read_text().replace("    code=stub+",'''    stub=stub.replace('static uint32_t reg[','static bool badHws;\\nstatic uint32_t reg[').replace('reg[a/4]=v;', 'reg[a/4]=(badHws && a==0x1a080)?0x40009000u:v;')
    code=stub+''')
p.write_text(s)
