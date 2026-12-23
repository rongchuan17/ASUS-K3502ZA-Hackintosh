#import "common.h"
static uint64_t now(void){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);}
int main(){@autoreleasepool{
 id<MTLDevice>d=MTLCreateSystemDefaultDevice();assert(d);
 id<MTLCommandQueue>q[2]={[d newCommandQueue],[d newCommandQueue]};
 id<MTLCommandBuffer>first=[q[0] commandBuffer];
 id enc=[first blitCommandEncoder];
 g_igblit=object_getClass(enc);
 g_sel_copyB2B=@selector(copyFromBuffer:sourceOffset:toBuffer:destinationOffset:size:);
 g_sel_commandBuffer=@selector(commandBuffer);
 g_b2b=[enc methodForSelector:g_sel_copyB2B];
 assert(g_b2b&&[enc respondsToSelector:g_sel_commandBuffer]);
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
 for(int t=0;t<20;t++)@autoreleasepool{
  usleep(65000);
  int counts[]={1,8,32,32,8};
  int count=counts[t%5];
  NSUInteger sizes[]={4096,1024,512,4096,16384};
  NSUInteger size=sizes[t%5];
  id<MTLCommandBuffer> cb[2];
  uint64_t before=g_stat_tmp_hits+g_stat_tmp_misses, prior=g_stat_b2b_aligned_calls;
  for(int i=0;i<2;i++){
   memset(dst[i].contents,0xa5,len);memset(ref[i],0xa5,len);
   cb[i]=[q[i] commandBuffer];assert(cb[i]);
  }
  uint64_t start=now();
  for(int i=0;i<2;i++){
   id<MTLBlitCommandEncoder> e=[cb[i] blitCommandEncoder];assert(e);
   for(int j=0;j<count;j++){
    NSUInteger off=j*16640+((j+t+i)%16)*4;
    w_b2b(e,g_sel_copyB2B,src[i],off,dst[i],off+64,size);
   }
   [e endEncoding];
  }
  uint64_t prepared=now(),live=g_stat_tmp_inflight_bytes;
  for(int i=0;i<2;i++)[cb[i] commit];
  for(int i=0;i<2;i++){[cb[i] waitUntilCompleted];assert(cb[i].status==4&&!cb[i].error);}
  uint64_t end=now();
  assert(g_stat_b2b_aligned_calls-prior==count*2&&!g_stat_tmp_inflight_bytes);
  for(int i=0;i<2;i++){
   for(int j=0;j<count;j++){
    NSUInteger off=j*16640+((j+t+i)%16)*4;
    memcpy(ref[i]+off+64,(uint8_t*)src[i].contents+off,size);
   }
   assert(!memcmp(ref[i],dst[i].contents,len));
  }
  printf("%d %d %lu %llu %llu %llu %llu\n",t,count,size,prepared-start,end-start,live,g_stat_tmp_hits+g_stat_tmp_misses-before);fflush(stdout);
 }
 for(int i=0;i<2;i++){[src[i] release];[dst[i] release];[q[i] release];}
}}
