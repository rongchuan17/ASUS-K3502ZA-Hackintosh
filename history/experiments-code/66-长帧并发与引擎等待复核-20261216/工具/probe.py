from pathlib import Path
s=next(Path('..').glob('48-*/工具/eight.mm')).read_text()
s=s.replace('U a,b,c,d,gs,ge;', 'U a,b,c,d,gs,ge,cs,ce,done;').replace('sizeof(Sample)==48','sizeof(Sample)==72')
s=s.replace('[a waitUntilCompleted];x.gs=', '[a waitUntilCompleted];x.done=ticks();x.cs=(U)(b.GPUStartTime*1e9);x.ce=(U)(b.GPUEndTime*1e9);x.gs=')
s=s.replace('FILE* fp=fopen(getenv("OUTFILE"),"wb");','''const char *output=getenv("OUTFILE");
 if(!output||!*output)return 18;
 FILE* fp=fopen(output,"wbx");''')
s=s.replace('for(auto &part:r)if(fwrite', '''const uint32_t hdr[]={0x31444352,1,sizeof(Sample),(uint32_t)n,(uint32_t)count};
 if(fwrite(hdr,sizeof(hdr),1,fp)!=1)return 19;
 unsigned invalid=0,reversed=0;
 for(auto &part:r)for(auto &x:part.timeline){
  if(!(x.a && x.a<=x.b && x.b<=x.c && x.c<=x.d && x.d<=x.done &&
       x.a<=x.gs && x.gs<=x.ge && x.ge<=x.done && x.c<=x.cs && x.cs<=x.ce && x.ce<=x.done))++invalid;
  else if(x.cs<x.ge)++reversed;
 }
 printf("TIMING invalid=%u compute_start_before_render_end=%u\\n",invalid,reversed);
 for(auto &part:r)if(fwrite''').replace('return (ptmo||','return (invalid||reversed||ptmo||')
assert 'x.cs=' in s
Path('工具/dual.mm').write_text(s)
