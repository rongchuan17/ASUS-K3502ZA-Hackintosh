#include <unistd.h>
#include <dlfcn.h>
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <mach-o/dyld.h>
#include <sys/stat.h>
#include <assert.h>
#include <time.h>
static int same(const char *a,const char *b){
 struct stat x,y;
 return a&&b&&!stat(a,&x)&&!stat(b,&y)&&x.st_dev==y.st_dev&&x.st_ino==y.st_ino;
}

static uint64_t now(void){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);}
int main(){@autoreleasepool{
 id<MTLDevice>d=MTLCreateSystemDefaultDevice();assert(d);
 const char *expected=getenv("XE_EXPECT");
 unsigned countImages=0;
 for(uint32_t i=0;i<_dyld_image_count();i++){
  const char *p=_dyld_get_image_name(i);
  if(p && [[@(p) lastPathComponent] isEqualToString:@"libxedrv.dylib"]){
   fprintf(stderr,"image %s\n",p);
   if(!same(p,expected))return 21;
   countImages++;
  }
 }
 if(countImages!=1)return 22;
 void *lib=dlopen(expected,RTLD_NOLOAD|RTLD_LAZY);
 assert(lib);
 typedef uint64_t U;
 void (*stats)(U*,U*,U*,U*,U*,U*,U*,U*,U*,U*)=dlsym(lib,"xedrv_get_cache_stats");
 assert(stats);U old[10]={},newer[10]={};
 id<MTLCommandQueue>q[2]={[d newCommandQueue],[d newCommandQueue]};
 id<MTLCommandBuffer>first=[q[0] commandBuffer];
 id enc=[first blitCommandEncoder];
 Dl_info info={};
 IMP imp=[enc methodForSelector:@selector(fillBuffer:range:value:)];
 assert(dladdr((void*)imp,&info)&&same(info.dli_fname,expected));
 [enc endEncoding];[first commit];[first waitUntilCompleted];assert(first.status==4);
 enum {stride=4288,count=32,bytes=count*stride};
 static uint8_t ref[2][bytes];
 id<MTLBuffer> dst[2];
 for(int i=0;i<2;i++){dst[i]=[d newBufferWithLength:bytes options:MTLResourceStorageModeShared];assert(dst[i]);}
 for(int t=0;t<20;t++)@autoreleasepool{
  usleep(70000);
  id<MTLCommandBuffer> cb[2];
  int sizes[]={64,4096,512,4097,4096};
  int colors[]={255,4,255,4,255};
  unsigned len=sizes[t%5],nc=colors[t%5];
  for(int i=0;i<2;i++){
   cb[i]=[q[i] commandBuffer];memset(dst[i].contents,0xa5,bytes);memset(ref[i],0xa5,bytes);
  }
  stats(old,old+1,old+2,old+3,NULL,NULL,NULL,NULL,NULL,NULL);
  U start=now();
  fprintf(stderr,"start %d %llu\n",t,start);
  for(int i=0;i<2;i++){
   id<MTLBlitCommandEncoder> e=[cb[i] blitCommandEncoder];
   for(int j=0;j<count;j++){
    int index=i*count+j;
    uint8_t v=1+(t*64+index)%nc;
    NSUInteger off=j*stride+64+((index+t)&63);
    [e fillBuffer:dst[i] range:NSMakeRange(off,len) value:v];
   }
   [e endEncoding];
  }
  U encoded=now();
  for(int i=0;i<2;i++)[cb[i] commit];
  for(int i=0;i<2;i++){[cb[i] waitUntilCompleted];assert(cb[i].status==4&&!cb[i].error);}
  U end=now();
  stats(newer,newer+1,newer+2,newer+3,NULL,NULL,NULL,NULL,NULL,NULL);
  for(int i=0;i<2;i++){
   for(int j=0;j<count;j++){
    int index=i*count+j;
    memset(ref[i]+j*stride+64+((index+t)&63),1+(t*64+index)%nc,len);
   }
   assert(!memcmp(ref[i],dst[i].contents,bytes));
  }
  printf("%d %u %u %llu %llu %llu %llu\n",t,len,nc,encoded-start,end-start,newer[0]-old[0],newer[1]-old[1]);fflush(stdout);
 }
 return 0;
}}
