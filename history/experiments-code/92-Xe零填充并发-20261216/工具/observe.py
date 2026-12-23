from pathlib import Path
s=next(Path('..').glob('86-*/order.mm')).read_text()
s=s.replace(' auto dev=MTLCreateSystemDefaultDevice();',''' auto dev=MTLCreateSystemDefaultDevice();
 void* xe=dlopen("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib",RTLD_NOLOAD|RTLD_LAZY);
 if(!xe)return 51;
 using Stats=void(*)(U*,U*,U*,U*,U*,U*,U*,U*,U*,U*);
 auto xeStats=(Stats)dlsym(xe,"xedrv_get_cache_stats");
 if(!xeStats)return 52;
 auto readStats=[&](int phase){
  U z[10]={};xeStats(z,z+1,z+2,z+3,z+4,z+5,z+6,z+7,z+8,z+9);
  fprintf(stderr,"XE %d",phase);for(U u:z)fprintf(stderr," %llu",u);fprintf(stderr,"\\n");
  return z[0]+z[1];
 };
 readStats(0);
''').replace(' double t0=ms();',' readStats(1);\n double t0=ms();').replace(' double elapsed=ms()-t0;',' double elapsed=ms()-t0;\n readStats(2);')
i=s.index(' return (invalid||reversed')
s=s[:i]+''' U before=readStats(3);
 auto control=[dev newCommandQueue];
 auto dest=[dev newBufferWithLength:4096 options:MTLResourceStorageModeShared];
 if(!control||!dest)return 53;
 memset(dest.contents,0xf1,4096);
 auto verify=[control commandBuffer];auto bl=[verify blitCommandEncoder];
 for(int step=0;step<8;++step)[bl fillBuffer:dest range:NSMakeRange(step*512,512) value:0];
 [bl endEncoding];[verify commit];[verify waitUntilCompleted];
 if(verify.error||verify.status!=MTLCommandBufferStatusCompleted)return 54;
 for(int j=0;j<4096;++j)if(((uint8_t*)dest.contents)[j])return 55;
 if(readStats(4)<before+8)return 56;
'''+s[i:]
Path('工具/order.mm').write_text(s)
s=Path('run.py').read_text().replace("for version in ('base','zero'):","for version in ('usage',):")
s=s.replace("with sp.Popen(['证据/'+version+'-blit']) as p:", """lib='/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib'
  env=dict(os.environ,V9MTL_INITFIX_LOG='1',V9MTL_INITFIX_DISABLE='1',DYLD_INSERT_LIBRARIES=lib,V9MTL_STATS_PATH=lib,V9MTL_V434_FORCE='1',OUTFILE=str(Path('证据/usage.bin').resolve()))
  with sp.Popen(['证据/order','8','200'],env=env) as p:""")
Path('usage.py').write_text(s)
