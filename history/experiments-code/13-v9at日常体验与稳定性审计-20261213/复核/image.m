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
static CIImage*filter(CIImage*im,int op,int i){
 CGRect r=im.extent;
 switch(op){
  case 0:return im;
  case 1:return [im imageByApplyingFilter:@"CIColorControls" withInputParameters:@{kCIInputSaturationKey:@.65,kCIInputBrightnessKey:@.1,kCIInputContrastKey:@1.12}];
  case 2:return [[[im imageByClampingToExtent] imageByApplyingFilter:@"CIGaussianBlur" withInputParameters:@{kCIInputRadiusKey:@8}]imageByCroppingToRect:r];
  case 3:return [im imageByCompositingOverImage:[[CIImage imageWithColor:[CIColor colorWithRed:.13 green:.26 blue:.42 alpha:1]] imageByCroppingToRect:r]];
  case 4:return [im imageByApplyingTransform:CGAffineTransformMake(-1,0,0,1,r.size.width,0)];
  case 5:return [im imageByApplyingFilter:@"CILanczosScaleTransform" withInputParameters:@{kCIInputScaleKey:@.5,kCIInputAspectRatioKey:@1}];
  case 6:return [im imageByApplyingFilter:@"CISharpenLuminance" withInputParameters:@{kCIInputSharpnessKey:@.35}];
  default:return [im imageByApplyingFilter:@"CIExposureAdjust" withInputParameters:@{kCIInputEVKey:@(.12*(i%4))}];
 }
}
static void compare(int w,int h){
 CIImage*im=make(w,h,3);for(int op=0;op<8;op++)@autoreleasepool{
 CIImage*result=filter(im,op,7);if(!result)exit(6);
 int ow=op==5?w/2:w,oh=op==5?h/2:h;CGRect rect=CGRectMake(0,0,ow,oh);size_t row=((ow*4+255)/256)*256;
 NSMutableData*aa=[NSMutableData dataWithLength:row*oh],*bb=[NSMutableData dataWithLength:row*oh];
 memset(aa.mutableBytes,0xad,aa.length);memset(bb.mutableBytes,0x19,bb.length);
 [cpu render:result toBitmap:aa.mutableBytes rowBytes:row bounds:rect format:kCIFormatRGBA8 colorSpace:cs];
 [gpu render:result toBitmap:bb.mutableBytes rowBytes:row bounds:rect format:kCIFormatRGBA8 colorSpace:cs];
 uint8_t*a=aa.mutableBytes,*b=bb.mutableBytes;long long total=0;int hist[256]={0},bad=0,large=0,worst=0,alpha=0;
 for(int y=0;y<oh;y++)for(int x=0;x<ow;x++){
 int peak=0;for(int k=0;k<4;k++){int i=y*row+4*x+k;int diff=abs(a[i]-b[i]);peak=MAX(peak,diff);total+=diff;alpha+=k==3&&diff>3;}
 hist[peak]++;worst=MAX(worst,peak);bad+=peak>3;large+=peak>12;
 }
 int acc=0,p99=0;for(;p99<256;p99++){acc+=hist[p99];if(acc>=ow*oh*.99)break;}
 printf("diff,%d,%d,%d,%d,%d,%d,%d,%d,%d,%.6f\n",w,h,op,ow*oh,bad,large,alpha,worst,p99,(double)total/(ow*oh*4));
 }}
static void bench(int w,int h,int test,int n){
 CIImage*im[3]={make(w,h,1),make(w,h,2),make(w,h,3)};
 MTLTextureDescriptor*td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:w height:h mipmapped:NO];
 td.storageMode=MTLStorageModePrivate;td.usage=MTLTextureUsageShaderRead|MTLTextureUsageShaderWrite|MTLTextureUsageRenderTarget;
 id<MTLTexture>dest=[dev newTextureWithDescriptor:td];if(!dest)exit(3);
 for(int i=0;i<n;i++)@autoreleasepool{
 double t=CACurrentMediaTime();CIImage*output=filter(im[i%3],test,i);if(!output)exit(7);id<MTLCommandBuffer>c=[q commandBuffer];
 [gpu render:output toMTLTexture:dest commandBuffer:c bounds:CGRectMake(0,0,w,h) colorSpace:cs];double ready=CACurrentMediaTime();
 [c commit];double sub=CACurrentMediaTime();[c waitUntilCompleted];double end=CACurrentMediaTime();if(c.status!=MTLCommandBufferStatusCompleted)exit(4);
 printf("bench,%d,%d,%d,%d,%.4f,%.4f,%.4f,%.4f,%.4f,%llu\n",w,h,test,i,(ready-t)*1000,(sub-ready)*1000,(end-sub)*1000,(end-t)*1000,(c.GPUEndTime-c.GPUStartTime)*1000,footprint());
 if(end-t>2)exit(5);
 }}
int main(int argc,char**argv){@autoreleasepool{
 setbuf(stdout,NULL);cs=CGColorSpaceCreateWithName(kCGColorSpaceSRGB);dev=MTLCreateSystemDefaultDevice();q=[dev newCommandQueue];
 NSDictionary*opts=@{kCIContextCacheIntermediates:@NO,kCIContextWorkingFormat:@(kCIFormatRGBAh)};
 gpu=[CIContext contextWithMTLCommandQueue:q options:opts];
 NSMutableDictionary*o=[opts mutableCopy];o[kCIContextUseSoftwareRenderer]=@YES;cpu=[CIContext contextWithOptions:o];
 if(!cpu||!gpu||!q)return 2;
 if(argc<2){compare(65,33);compare(256,128);compare(641,361);compare(1280,720);}
 else{int reverse=atoi(argv[1]);int w[]={960,1920,2880},h[]={540,1080,1620};int ops[]={0,1,2,3};
 for(int j=0;j<3;j++)for(int k=0;k<4;k++)@autoreleasepool{int a=reverse?2-j:j,b=reverse?3-k:k;bench(w[a],h[a],ops[b],27);}}
 CGColorSpaceRelease(cs);
}}
