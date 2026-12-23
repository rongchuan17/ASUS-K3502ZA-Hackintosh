#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#import <os/lock.h>
#include <time.h>
#include <unistd.h>
#define LOG(...)
static int g_xe_verbose;
#include "base.h"
static uint64_t now(void){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);}
static unsigned char src[4*1024*1024],x[sizeof(src)],y[sizeof(src)];
int main(){@autoreleasepool{
 id<MTLDevice> dev=MTLCreateSystemDefaultDevice();
 id<MTLCommandQueue> q=[dev newCommandQueue];if(!q)return 1;
 unsigned widths[]={32,128,256,512,1024,64,16,8};
 for(int n=0;n<32;n++)@autoreleasepool{
  unsigned w=widths[n%8],h=(n/8==2)?w/2:w;
  unsigned seed=492+n;
  for(unsigned j=0;j<w*h*4;j++){
    seed=seed*1664525u+1013904223u;
    src[j]=n/8==1?(j/4%2)*255:(seed>>24);
  }
  MTLPixelFormat pf=n/8==3?MTLPixelFormatBGRA8Unorm:MTLPixelFormatRGBA8Unorm;
  MTLTextureDescriptor *d=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:pf width:w height:h mipmapped:YES];
  d.usage=MTLTextureUsageShaderRead;
  usleep(18000);
  uint64_t t=now();
  id<MTLTexture> tex=nc_copia_mip(dev,src,d,0,4*w);
  uint64_t f=now();if(!tex)return 2;
  id<MTLCommandBuffer> b=[q commandBuffer];id<MTLBlitCommandEncoder> e=[b blitCommandEncoder];
  [e synchronizeResource:tex];[e endEncoding];[b commit];[b waitUntilCompleted];
  if(b.status!=MTLCommandBufferStatusCompleted||b.error)return 3;
  unsigned wrong[6]={},total=0,delta=0;
  for(unsigned l=0;l<d.mipmapLevelCount;l++){
   unsigned u=MAX(1,w>>l),v=MAX(1,h>>l);
   [tex getBytes:y bytesPerRow:u*4 fromRegion:MTLRegionMake2D(0,0,u,v) mipmapLevel:l];
   if(!l){if(memcmp(src,y,u*v*4))return 4;}
   else{
    unsigned stride=4*MAX(1,w>>(l-1)),step=h>>(l-1)>1?stride:0,dx=w>>(l-1)>1?4:0;
    for(unsigned j=0;j<v;j++)for(unsigned i=0;i<u*4;i++){
     const unsigned char *p=x+(2*j)*stride+2*(i&~3u)+(i&3u);
     unsigned s=p[0]+p[dx]+p[step]+p[step+dx],val=y[j*u*4+i];
     for(int k=0;k<4;k++)wrong[k]+=(s+k)/4!=val;
     wrong[4]+=(s+1+((s>>2)&1))/4!=val;
     wrong[5]+=((unsigned)lrintf(((p[0]/255.f+p[dx]/255.f)+(p[step]/255.f+p[step+dx]/255.f))*63.75f)!=val);
     delta=MAX(delta,abs((int)val-(int)((s+2)/4)));
     total++;
    }
   }
   memcpy(x,y,u*v*4);
  }
  printf("%d %u %u %u %llu %u %u %u %u %u %u %u %u\n",n,w,h,(unsigned)pf,f-t,total,wrong[0],wrong[1],wrong[2],wrong[3],wrong[4],wrong[5],delta);fflush(stdout);
  [tex release];
 }
 [q release];return 0;
}}
