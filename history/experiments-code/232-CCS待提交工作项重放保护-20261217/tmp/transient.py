from pathlib import Path
p=Path('tests/pending.py')
s=p.read_text().replace('static int failAt=-1, reads;', 'static int failAt=-1, reads; static unsigned elMask,elIndex,slotReads;')
s=s.replace('    code=stub+',"""    stub=stub.replace('memcpy(&v,(void*)(p+off),sizeof(v));return true;', '''memcpy(&v,(void*)(p+off),sizeof(v));
 if(elMask && off==0x30 && sizeof(v)==32 && (elMask & (1u<<slotReads++))){
  uint64_t el=0x1234;
  memcpy((uint8_t*)&v+elIndex*8,&el,8);
 }
 return true;''')
    code=stub+""")
p.write_text(s)
p=Path('tests/pending.cpp')
s=p.read_text().replace('  unsigned blocked=0;', '  unsigned blocked=0,transient=0;')
s=s.replace('   setup(1,n,1,0,false);mutate();','''   for(unsigned m=1;m<16;m++){
    setup(1,n,1,0,false);auto before=xeRecCapturePreReset(acc,1);
    put(cs[1],0x1c04,7u);elMask=m;elIndex=1+2*(1-n);slotReads=0;
    bool ok=xeRecResubmitPendingIfDropped(acc,1,before);elMask=0;
    if(ok){printf("transient EL1 admitted: bank=%u mask=%u\\n",n,m);++transient;}
    assert(manual==unsigned(ok) && ct[1][0xc9]==manual);
   }
   setup(1,n,1,0,false);''')
s=s.replace('  sfw(acc,false,7);assert(!fw);','''  sfw(acc,false,7);assert(!fw);
  printf("transient EL1 accepted=%u/30\\n",transient);''')
p.write_text(s)
