from pathlib import Path
def read(p):return next(Path('..').glob(p)).read_text()
s=read('148-*/工具/actual.m')
s=s.replace('#import "common.h"', '''#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <mach-o/dyld.h>
#include <sys/stat.h>
#include <assert.h>
#include <time.h>
static int same(const char *a,const char *b){
 struct stat x,y;
 return a&&b&&!stat(a,&x)&&!stat(b,&y)&&x.st_dev==y.st_dev&&x.st_ino==y.st_ino;
}
''')
a=s.index(' void *lib=');b=s.index(' assert(lib);')
s=s[:a]+''' const char *expected=getenv("XE_EXPECT");
 unsigned countImages=0;
 for(uint32_t i=0;i<_dyld_image_count();i++){
  const char *p=_dyld_get_image_name(i);
  if(p && [[@(p) lastPathComponent] isEqualToString:@"libxedrv.dylib"]){
   fprintf(stderr,"image %s\\n",p);
   if(!same(p,expected))return 21;
   countImages++;
  }
 }
 if(countImages!=1)return 22;
 void *lib=dlopen(expected,RTLD_NOLOAD|RTLD_LAZY);
'''+s[b:]
a=s.index(' g_igblit=');b=s.index(' [enc endEncoding]')
s=s[:a]+''' Dl_info info={};
 IMP imp=[enc methodForSelector:@selector(copyFromBuffer:sourceOffset:toBuffer:destinationOffset:size:)];
 if(!dladdr((void*)stats,&info)||!same(info.dli_fname,expected))return 23;
 if(!dladdr((void*)imp,&info))return 24;
 fprintf(stderr,"copy %s\\n",info.dli_fname);
 if(!same(info.dli_fname,expected))return 25;
'''+s[b:]
s=s.replace(', prior=g_stat_b2b_aligned_calls','').replace('uint64_t before=g_stat_tmp_hits+g_stat_tmp_misses;', '').replace(',live=g_stat_tmp_inflight_bytes','').replace('t<10','t<20').replace('  printf("%d %d %lu','  printf("%d %d %lu').replace('%llu\\n",t,count','%llu %llu %llu %llu\\n",t,count').replace('newer[4]+newer[5]-old[4]-old[5]);','newer[4]+newer[5]-old[4]-old[5],start,prepared,end);')
Path('probe.m').write_text(s)
env=''' trial=Path('trial/libxedrv.dylib').resolve()
 original=Path('/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib')
 alt=n.startswith('x')
 assert hashlib.sha256(trial.read_bytes()).hexdigest()=='0568c37f48ad70351267df98953f906561a5d7c9904e99a1e344d35e9399b2e6'
 assert hashlib.sha256(original.read_bytes()).hexdigest()=='89e6a0e0278c7b544ee760d75ff035d47ffbfb72558976901264cd44f61a882f'
 env=dict(os.environ,XE_EXPECT=str(trial if alt else original))
 if alt:env['DYLD_LIBRARY_PATH']=str(trial.parent)
'''
s=read('148-*/actual.py').replace(" check(n+'-before')",env+" check(n+'-before')").replace("['证据/'+'actual'],stdout","['./probe'],env=env,stdout").replace('==10,p.returncode','==20,p.returncode')
Path('run.py').write_text(s)
Path('env.inc').write_text(env)
