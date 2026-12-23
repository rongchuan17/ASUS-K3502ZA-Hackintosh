from pathlib import Path
s=Path('工具/blit.m').read_text()
s='#include <dlfcn.h>\n'+s.replace(' id<MTLCommandQueue>q[2]', ''' void *lib=dlopen("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib",RTLD_NOLOAD|RTLD_LAZY);
 assert(lib);
 typedef uint64_t U;
 void (*stats)(U*,U*,U*,U*,U*,U*,U*,U*,U*,U*)=dlsym(lib,"xedrv_get_cache_stats");
 assert(stats);U old[10]={},newer[10]={};
 id<MTLCommandQueue>q[2]''')
s=s.replace('for(int t=0;t<20;t++)','for(int t=0;t<10;t++)').replace('  uint64_t start=now();','''  stats(NULL,NULL,NULL,NULL,old+4,old+5,old+6,old+7,old+8,old+9);
  uint64_t start=now();''')
s=s.replace('    w_b2b(e,g_sel_copyB2B,src[i],off,dst[i],off+64,size);','''    [e copyFromBuffer:src[i] sourceOffset:off toBuffer:dst[i] destinationOffset:off+64 size:size];''')
s=s.replace('  assert(g_stat_b2b_aligned_calls-prior==count*2&&!g_stat_tmp_inflight_bytes);','''  stats(NULL,NULL,NULL,NULL,newer+4,newer+5,newer+6,newer+7,newer+8,newer+9);
  assert(newer[8]-old[8]==count*2 && newer[9]-old[9]==count*2*size && !newer[6]);''')
s=s.replace('live,g_stat_tmp_hits+g_stat_tmp_misses-before','newer[7],newer[4]+newer[5]-old[4]-old[5]')
Path('工具/actual.m').write_text(s)
s=Path('run.py').read_text().replace("('new' if n.startswith('x') else 'base')","'actual'").replace('==20,p.returncode','==10,p.returncode')
Path('actual.py').write_text(s)
