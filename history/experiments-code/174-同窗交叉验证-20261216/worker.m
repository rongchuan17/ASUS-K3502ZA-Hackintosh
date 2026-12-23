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
 IMP imp=[enc methodForSelector:@selector(copyFromBuffer:sourceOffset:toBuffer:destinationOffset:size:)];
 if(!dladdr((void*)stats,&info)||!same(info.dli_fname,expected))return 23;
 if(!dladdr((void*)imp,&info))return 24;
 fprintf(stderr,"copy %s\n",info.dli_fname);
 if(!same(info.dli_fname,expected))return 25;
 IMP fill=[enc methodForSelector:@selector(fillBuffer:range:value:)];
 assert(dladdr((void*)fill,&info)&&same(info.dli_fname,expected));
 [enc endEncoding];[first commit];[first waitUntilCompleted];assert(first.status==4);
 const NSUInteger len=32*16640;
 id<MTLBuffer>src[2],dst[2];
 for(int i=0;i<2;i++){
  src[i]=[d newBufferWithLength:len options:MTLResourceStorageModeShared];
  dst[i]=[d newBufferWithLength:len options:MTLResourceStorageModeShared];
  assert(src[i]&&dst[i]);
  for(NSUInteger j=0;j<len;j++)((uint8_t*)src[i].contents)[j]=(uint8_t)((j*73)^(j>>9)^(i*137));
 }
 static uint8_t ref[2][32*16640];
 puts("ready");fflush(stdout);for(int t=0;t<14;t++)@autoreleasepool{
  if(getchar()!=65)return 41;
  int counts[]={1,8,32,32,8};
  int count=counts[3];
  NSUInteger sizes[]={4096,1024,512,4096,16384};
  NSUInteger size=sizes[3];
  id<MTLCommandBuffer> cb[2];
  
  for(int i=0;i<2;i++){
   memset(dst[i].contents,0xa5,len);memset(ref[i],0xa5,len);
   cb[i]=[q[i] commandBuffer];assert(cb[i]);
  }
  stats(NULL,NULL,NULL,NULL,old+4,old+5,old+6,old+7,old+8,old+9);
  uint64_t start=now();
  for(int i=0;i<2;i++){
   id<MTLBlitCommandEncoder> e=[cb[i] blitCommandEncoder];assert(e);
   for(int j=0;j<count;j++){
    NSUInteger off=j*16640+((j+t+i)%16)*4;
    [e copyFromBuffer:src[i] sourceOffset:off toBuffer:dst[i] destinationOffset:off+64 size:size];
    [e fillBuffer:dst[i] range:NSMakeRange(off+64+size/2,MIN(size/2,4096)) value:1+(t*37+j*11+i)%255];
   }
   [e endEncoding];
  }
  uint64_t prepared=now();
  for(int i=0;i<2;i++)[cb[i] commit];
  for(int i=0;i<2;i++){[cb[i] waitUntilCompleted];assert(cb[i].status==4&&!cb[i].error);}
  uint64_t end=now();
  stats(NULL,NULL,NULL,NULL,newer+4,newer+5,newer+6,newer+7,newer+8,newer+9);
  assert(newer[8]-old[8]==count*2 && newer[9]-old[9]==count*2*size && !newer[6]);
  for(int i=0;i<2;i++){
   for(int j=0;j<count;j++){
    NSUInteger off=j*16640+((j+t+i)%16)*4;
    memcpy(ref[i]+off+64,(uint8_t*)src[i].contents+off,size);
    memset(ref[i]+off+64+size/2,1+(t*37+j*11+i)%255,MIN(size/2,4096));
   }
   assert(!memcmp(ref[i],dst[i].contents,len));
  }
  printf("%d %d %lu %llu %llu %llu %llu %llu %llu %llu\n",t,count,size,prepared-start,end-start,newer[7],newer[4]+newer[5]-old[4]-old[5],start,prepared,end);fflush(stdout);
 }
 for(int i=0;i<2;i++){[src[i] release];[dst[i] release];[q[i] release];}
}}
