from pathlib import Path
src=Path('reference.mm').read_text()
def change(a,b):
 global src
 assert src.count(a)==1,a
 src=src.replace(a,b)
change('#import <Foundation', '#include "bands.hpp"\n#import <Foundation')
change('const int order[6][3]={{0,1,2},{2,1,0},{1,2,0},{0,2,1},{2,0,1},{1,0,2}};','const int order[12]={1,4,4,1,4,1,1,4,1,4,4,1};')
change('i<18','i<12')
change('int mode=i<0?0:order[i/3][i%3],parts=1,dispatches=mode==2?4:1;', 'int mode=i<0?1:order[i],parts=1;')
change('2+i/3','2+i/2')
change('i%3 && memcmp','i%2 && memcmp')
change('if(mode!=1)[cb[0] commit];','[cb[0] commit];')
change('if(mode==1)[cb[0] commit];','')
a=src.index('  for(int k=0;k<dispatches;k++)')
b=src.index('[e endEncoding];',a)
src=src[:a]+'''  if(!e || cp.maxTotalThreadsPerThreadgroup<128)return 16;
  [e setComputePipelineState:cp];[e setTexture:tex[0] atIndex:0];
  if(!bands::encode(2048,8,mode,[&](bands::Slice tile){
   unsigned u[4]={loops,seed,tile.row,0};
   [e setBytes:u length:sizeof(u) atIndex:0];
   [e dispatchThreads:MTLSizeMake(128,tile.count,1) threadsPerThreadgroup:MTLSizeMake(16,8,1)];
  }))return 17;
  '''+src[b:]
change('if(t1!=t0','if(w1!=w0||t1!=t0')
change('if(loops<64||loops>4096)', 'if(loops!=1536)')
Path('paired.mm').write_text(src)
