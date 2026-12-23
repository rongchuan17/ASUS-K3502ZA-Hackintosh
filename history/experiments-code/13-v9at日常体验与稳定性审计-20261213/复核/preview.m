#import <Foundation/Foundation.h>
#import <CoreImage/CoreImage.h>
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>
#include <stdio.h>
#include <mach/mach.h>
static CIContext *cpu,*gpu;static CGColorSpaceRef cs;static id<MTLDevice>dev;static id<MTLCommandQueue>q;
static uint64_t footprint(void){
 task_vm_info_data_t v={0};mach_msg_type_number_t n=TASK_VM_INFO_COUNT;
 if(task_info(mach_task_self(),TASK_VM_INFO,(task_info_t)&v,&n))return 0;return v.phys_footprint;
}
static CIImage*make(int w,int h,int seed){
 NSMutableData*data=[NSMutableData dataWithLength:w*h*4];uint8_t*p=data.mutableBytes;
 for(int y=0;y<h;y++)for(int x=0;x<w;x++){
 unsigned alpha=((x/23+y/19+seed)%5)*51+51;
 int idx=4*(y*w+x);
 p[idx]=((x+3*seed)%256)*alpha/255;p[idx+1]=((y+9*seed)%256)*alpha/255;p[idx+2]=((x^y^seed)&255)*alpha/255;p[idx+3]=alpha;
 }
 return [CIImage imageWithBitmapData:data bytesPerRow:w*4 size:CGSizeMake(w,h) format:kCIFormatRGBA8 colorSpace:cs];
}
static CIContext *low;
static CIImage*effect(CIImage*im,int k){
 CGRect rect=im.extent;
 if(k==2)im=[im imageByApplyingTransform:CGAffineTransformMakeScale(.5,.5)];
 CIImage*blur=[[im imageByClampingToExtent] imageByApplyingFilter:@"CIGaussianBlur" withInputParameters:@{kCIInputRadiusKey:@(k==2?4:8)}];
 if(k==2)blur=[blur imageByApplyingTransform:CGAffineTransformMakeScale(2,2)];
 return [blur imageByCroppingToRect:rect];
}
int main(){@autoreleasepool{
 setbuf(stdout,NULL);cs=CGColorSpaceCreateWithName(kCGColorSpaceSRGB);dev=MTLCreateSystemDefaultDevice();q=[dev newCommandQueue];
 gpu=[CIContext contextWithMTLCommandQueue:q options:@{kCIContextCacheIntermediates:@NO,kCIContextWorkingFormat:@(kCIFormatRGBAh)}];
 low=[CIContext contextWithMTLCommandQueue:q options:@{kCIContextCacheIntermediates:@NO,kCIContextWorkingFormat:@(kCIFormatRGBA8)}];
 if(!gpu||!low||!q)return 2;
 int w=1920,h=1080;CIImage*ims[3]={make(w,h,1),make(w,h,2),make(w,h,3)};
 MTLTextureDescriptor*td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:w height:h mipmapped:NO];
 td.storageMode=MTLStorageModePrivate;td.usage=MTLTextureUsageShaderRead|MTLTextureUsageShaderWrite|MTLTextureUsageRenderTarget;
 id<MTLTexture>dest=[dev newTextureWithDescriptor:td];if(!dest)return 3;
 id<MTLBuffer>buf=[dev newBufferWithLength:w*h*4 options:MTLResourceStorageModeShared];if(!buf)return 4;
 NSData*reference[3]={nil,nil,nil};int order[]={0,1,2,2,1,0};
 for(int round=0;round<6;round++){
 int k=order[round];CIContext*active=k==1?low:gpu;
 for(int i=0;i<54;i++)@autoreleasepool{
 double start=CACurrentMediaTime();CIImage*filtered=effect(ims[i%3],k);if(!filtered)return 5;
 id<MTLCommandBuffer>cb=[q commandBuffer];
 [active render:filtered toMTLTexture:dest commandBuffer:cb bounds:CGRectMake(0,0,w,h) colorSpace:cs];
 double encode=CACurrentMediaTime();[cb commit];[cb waitUntilCompleted];double end=CACurrentMediaTime();
 if(cb.status!=MTLCommandBufferStatusCompleted)return 6;
 printf("time,%d,%d,%d,%.5f,%.5f,%.5f,%.5f,%llu\n",round,k,i,(encode-start)*1e3,(end-encode)*1e3,(end-start)*1e3,(cb.GPUEndTime-cb.GPUStartTime)*1e3,footprint());
 if(i>=51){
 int index=i%3;id<MTLCommandBuffer>read=[q commandBuffer];id<MTLBlitCommandEncoder>bl=[read blitCommandEncoder];
 [bl copyFromTexture:dest sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(w,h,1) toBuffer:buf destinationOffset:0 destinationBytesPerRow:4*w destinationBytesPerImage:w*h*4];
 [bl endEncoding];[read commit];[read waitUntilCompleted];if(read.status!=MTLCommandBufferStatusCompleted)return 7;
 if(!round)reference[index]=[NSData dataWithBytes:buf.contents length:buf.length];
 const uint8_t*a=reference[index].bytes,*b=buf.contents;
 long long sum=0;int peak=0,over3=0,over12=0,lo=255,hi=0;
 for(int px=0;px<w*h;px++){
 int mx=0;for(int ch=0;ch<4;ch++){int offset=4*px+ch,val=abs(a[offset]-b[offset]);sum+=val;mx=MAX(mx,val);lo=MIN(lo,b[offset]);hi=MAX(hi,b[offset]);}
 peak=MAX(peak,mx);over3+=mx>3;over12+=mx>12;
 }
 printf("diff,%d,%d,%d,%lld,%d,%d,%d,%d,%d\n",round,k,index,sum,peak,over3,over12,lo,hi);
 }
 }}
 CGColorSpaceRelease(cs);
}}
