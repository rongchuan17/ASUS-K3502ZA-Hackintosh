from pathlib import Path
import difflib
base=next(Path('..').glob('111-*'))
src=(base/'order.mm').read_text()
s=src.replace('count>4096','count>32').replace('paint(device','paint(float4 loc [[position]],device').replace('history[i]*17u','(history[i*16384u]&255u)*17u').replace('0.25f,0.5f','floor(loc.x)/255.f,floor(loc.y)/255.f')
a=s.index('    uint2 pos');b=s.index('\n}',a)
s=s[:a]+'''    uint2 pos=uint2(t%128u,t/128u);
    uint4 c=uint4(round(img.read(pos)*255.0f));
    history[(i+1)*16384u+t]=c.r|(c.g<<8)|(c.b<<16)|(c.a<<24);'''+s[b:]
s=s.replace('(count+1)*sizeof','(count+1)*16384*sizeof').replace('history+count+1','history+(count+1)*16384')
s=s.replace('    [ce dispatchThreads:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)]','    [ce dispatchThreads:MTLSizeMake(16384,1,1) threadsPerThreadgroup:MTLSizeMake(64,1,1)]')
s=s.replace('result.wrong+=history[k+1]!=expect;', '''for(unsigned t=0;t<16384;t++){
      unsigned want=expect|((t%128)<<8)|((t/128)<<16)|0xff000000u;
      unsigned got=history[(k+1)*16384+t];
      if(got!=want && result.wrong++<4)fprintf(stderr,"BAD %d %d %u %08x %08x\\n",j,k,t,want,got);
   }''')
Path('order.mm').write_text(s)
Path('changes.diff').write_text(''.join(difflib.unified_diff(src.splitlines(True),s.splitlines(True))))
Path('run.py').write_text((base/'resume.py').read_text())
