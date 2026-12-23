#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/message.h>
#include <assert.h>
#include <time.h>
static SEL g_sel_commandBuffer;
static _Thread_local uint32_t reference[32768];
static int g_mip_fix_off;
static uint64_t g_stat_mipfix_calls,g_stat_mipfix_levels,g_stat_mipfix_fallbacks;
static BOOL xe_is_igblit(id s){return YES;}
static void xe_mip_failed(id t){abort();}
static void gen(id s,SEL c,id t){[s generateMipmapsForTexture:t];}
static IMP g_gen_mip=(IMP)gen;
#include "a.h"
#include "b.h"
static uint64_t now(void){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);}
static int run(id<MTLDevice> dev,id<MTLCommandQueue> q,int version,int width,int height,int count,int levels,int seed,MTLTextureType type){
 @autoreleasepool{
  MTLTextureDescriptor *d=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:width height:height mipmapped:YES];
  d.textureType=type;d.arrayLength=(type==MTLTextureTypeCube?1:count);d.mipmapLevelCount=levels;
  d.usage=MTLTextureUsageShaderRead|MTLTextureUsageRenderTarget;d.storageMode=MTLStorageModeManaged;
  id<MTLTexture> t=[[dev newTextureWithDescriptor:d] autorelease];assert(t);
  uint32_t px[1024],colors[32];assert(width*height<=1024&&count<=32);
  for(int sl=0;sl<count;sl++){
   colors[sl]=0xff000000|((seed+sl*39)&255)|(((sl*53+17)&255)<<8)|(((sl*73+5)&255)<<16);
   for(int j=0;j<width*height;j++)px[j]=colors[sl] ^ ((j*0x1379u+sl*0xa93u+seed*0xf102u)&0xffffff);
   [t replaceRegion:MTLRegionMake2D(0,0,width,height) mipmapLevel:0 slice:sl withBytes:px bytesPerRow:4*width bytesPerImage:4*width*height];
  }
  id<MTLCommandBuffer> cb=[q commandBuffer];id<MTLBlitCommandEncoder> e=[cb blitCommandEncoder];assert(e);
  assert([e respondsToSelector:g_sel_commandBuffer]);
  uint64_t t0=now();
  (version==25?mip_a:mip_b)(e,@selector(generateMipmapsForTexture:),t);
  uint64_t t1=now();
  [e synchronizeResource:t];[e endEncoding];[cb commit];[cb waitUntilCompleted];uint64_t t2=now();
  if(cb.status!=MTLCommandBufferStatusCompleted||cb.error){NSLog(@"%@",cb.error);return 2;}
  int checked=0,wrong=0;
  for(int sl=0;sl<count;sl++)for(int l=0;l<levels;l++){
   int w=MAX(1,width>>l),h=MAX(1,height>>l);
   memset(px,0,sizeof(px));[t getBytes:px bytesPerRow:4*w bytesPerImage:4*w*h fromRegion:MTLRegionMake2D(0,0,w,h) mipmapLevel:l slice:sl];
   for(int j=0;j<w*h;j++){assert(checked<32768);
    if(version==25)reference[checked]=px[j];
    uint32_t want=l==0 ? (colors[sl] ^ ((j*0x1379u+sl*0xa93u+seed*0xf102u)&0xffffff)) : reference[checked];
    checked++;if(px[j]!=want || (px[j]>>24)!=255){
    if(!wrong)fprintf(stderr,"v%d %dx%d slice=%d level=%d idx=%d got=%x expected=%x\n",version,width,height,sl,l,j,px[j],want);wrong++;
   }}
  }
  printf("%d %d %d %d %d %d %d %d %llu %llu\n",version,width,height,count,levels,seed,checked,wrong,t1-t0,t2-t0);fflush(stdout);
  return wrong?3:0;
 }
}
int main(int argc,char**argv){@autoreleasepool{
 id<MTLDevice> dev=MTLCreateSystemDefaultDevice();id<MTLCommandQueue> q=[dev newCommandQueue];assert(q);
 int cases[][4]={{4,32,4,6},{3,32,4,6},{1,16,8,5},{2,16,8,5},{3,4,4,2},{4,4,6,3},{3,3,6,2},{3,32,1,6},{4,64,16,7},{3,64,16,7}};

 g_sel_commandBuffer=sel_registerName("commandBuffer");
 id<MTLCommandQueue> qs[4]={q,[dev newCommandQueue],[dev newCommandQueue],[dev newCommandQueue]};
 id<MTLCommandQueue> *pool=qs;
 int (*suite)[4]=cases;
 __block int errors=0;
 dispatch_apply(4,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^(size_t lane){
  for(int j=0;j<3;j++)for(int i=0;i<10;i++)for(int k=0;k<2;k++){
   if(__atomic_load_n(&errors,__ATOMIC_RELAXED))return;
   int *u=suite[(i+lane*3)%10];
   int ret=run(dev,pool[lane],25+k,u[0],u[1],u[2],u[3],j+lane*10+19,u[2]==6?MTLTextureTypeCube:u[2]==1?MTLTextureType2D:MTLTextureType2DArray);
   if(ret){__atomic_fetch_add(&errors,1,__ATOMIC_RELAXED);return;}
  }
 });
 for(int i=0;i<4;i++)[pool[i] release];
 [dev release];return errors||g_stat_mipfix_calls!=240||g_stat_mipfix_fallbacks;
}}
