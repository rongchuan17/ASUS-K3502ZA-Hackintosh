from pathlib import Path
s=Path('工具/pixels.m').read_text().replace('g_sel_commandBuffer=sel_registerName("commandBuffer");assert','assert')
s=s[:s.index(' int calls=0;')]+'''
 assert(argc==2);int v=atoi(argv[1]);assert(v==25||v==26);
 g_sel_commandBuffer=sel_registerName("commandBuffer");
 id<MTLCommandQueue> qs[4]={q,[dev newCommandQueue],[dev newCommandQueue],[dev newCommandQueue]};
 id<MTLCommandQueue> *pool=qs;int (*suite)[4]=cases;
 __block int errors=0;
 fprintf(stderr,"START %llu\\n",now());
 dispatch_apply(4,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^(size_t lane){
  for(int j=0;j<320;j++){
   if(__atomic_load_n(&errors,__ATOMIC_RELAXED))return;
   int *u=suite[8+((j+lane)%2)];
   int ret=run(dev,pool[lane],v,u[0],u[1],u[2],u[3],j+lane*320+1,MTLTextureType2DArray);
   if(ret){__atomic_fetch_add(&errors,1,__ATOMIC_RELAXED);return;}
  }
 });
 fprintf(stderr,"END %llu\\n",now());
 for(int i=0;i<4;i++)[pool[i] release];
 [dev release];return errors||g_stat_mipfix_calls!=1280||g_stat_mipfix_fallbacks;
}}
'''
Path('证据/load.m').write_text(s)
s=next(Path('..').glob('75-*/run.py')).read_text()
s=s[:s.index('def test(')]+'''def test(name,v,stop):
 with open(name+'.csv','x') as f,open(name+'.timing','x') as log,sp.Popen(['./证据/load','25' if v=='A' else '26'],stdout=f,stderr=log) as p:
  while p.poll() is None:
   if stop.wait(.02):p.terminate();break
  return p.wait(timeout=3)==0
def run(i,v):
 name=str(i)+v
'''+s[s.index(" check(name+'-before')"):]
s=s.replace("name+'-dual','dual',v,lib,stop","name,v,stop")
Path('load.py').write_text(s)
