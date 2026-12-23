#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOSurface/IOSurface.h>
#include <mach/mach.h>
#include <dlfcn.h>
#include <stdio.h>
static void (*stats)(uint64_t*,uint64_t*,uint64_t*,uint64_t*);
static void report(int n){
 task_vm_info_data_t v={0};mach_msg_type_number_t count=TASK_VM_INFO_COUNT;
 task_info(mach_task_self(),TASK_VM_INFO,(task_info_t)&v,&count);
 uint64_t p,f,o,t;stats(&p,&f,&o,&t);
 printf("cycles=%d footprint=%llu pending=%llu flight=%llu oom=%llu timeout=%llu\n",n,v.phys_footprint,p,f,o,t);
}
static void finish(id<MTLCommandBuffer> c){
 [c commit];[c waitUntilCompleted];if(c.status!=MTLCommandBufferStatusCompleted){NSLog(@"%@",c.error);exit(5);}
}
int main(void){@autoreleasepool{
 setbuf(stdout,NULL);
 id<MTLDevice>d=MTLCreateSystemDefaultDevice();id<MTLCommandQueue>q=[d newCommandQueue];
 void *h=dlopen("/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib",RTLD_NOLOAD|RTLD_LAZY);
 if(!q||!h||!(stats=dlsym(h,"v9hdr10sync_get_tracking_stats")))return 2;
 NSError *err=nil;
 id<MTLLibrary>lib=[d newLibraryWithSource:@"#include <metal_stdlib>\nusing namespace metal;\nkernel void white(texture2d<float,access::write> dst [[texture(0)]],uint2 p [[thread_position_in_grid]]){dst.write(float4(1.0),p);}" options:nil error:&err];
 id<MTLComputePipelineState>pipe=lib?[d newComputePipelineStateWithFunction:[lib newFunctionWithName:@"white"] error:&err]:nil;
 if(!pipe){NSLog(@"%@",err);return 3;}
 id<MTLBuffer>white=[d newBufferWithLength:16384 options:MTLResourceStorageModeShared];
 id<MTLBuffer>out=[d newBufferWithLength:16384 options:MTLResourceStorageModeShared];
 if(!white||!out)return 4;
 memset(white.contents,255,16384);
 int bad=0;
 for(int i=-36;i<2000;i++){
 if(i>=0&&!(i%250))report(i);
 @autoreleasepool{
 int k=i<0?(36+i)%12:i%2,mode=i<0?k%3:i%2,hdr=k>=3&&k<6,w=k<6?64:k<9?4:5;
 OSType fmt=hdr?'l10r':'BGRA';
 NSDictionary *props=@{(id)kIOSurfaceWidth:@(w),(id)kIOSurfaceHeight:@(w),(id)kIOSurfaceBytesPerElement:@4,(id)kIOSurfaceBytesPerRow:@256,(id)kIOSurfaceAllocSize:@(256*w),(id)kIOSurfacePixelFormat:@(fmt)};
 IOSurfaceRef s=IOSurfaceCreate((__bridge CFDictionaryRef)props);if(!s)return 6;
 MTLTextureDescriptor* td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:hdr?MTLPixelFormatRGB10A2Unorm:MTLPixelFormatBGRA8Unorm width:w height:w mipmapped:NO];
 td.storageMode=MTLStorageModeManaged;td.usage=MTLTextureUsageShaderWrite|MTLTextureUsageShaderRead|MTLTextureUsageRenderTarget;
 id<MTLTexture> tex=[d newTextureWithDescriptor:td iosurface:s plane:0];CFRelease(s);if(!tex)return 7;
 id<MTLCommandBuffer>cb=[q commandBuffer];
 uint64_t p0,p1,p2,fl;stats(&p0,NULL,NULL,NULL);
 MTLOrigin zero=MTLOriginMake(0,0,0);MTLSize dim=MTLSizeMake(w,w,1);
 if(mode==0){
 MTLRenderPassDescriptor*r=[MTLRenderPassDescriptor renderPassDescriptor];r.colorAttachments[0].texture=tex;r.colorAttachments[0].loadAction=MTLLoadActionClear;r.colorAttachments[0].storeAction=MTLStoreActionStore;r.colorAttachments[0].clearColor=MTLClearColorMake(1,1,1,1);
 [[cb renderCommandEncoderWithDescriptor:r] endEncoding];
 }else if(mode==1){
 id<MTLBlitCommandEncoder>b=[cb blitCommandEncoder];[b copyFromBuffer:white sourceOffset:0 sourceBytesPerRow:256 sourceBytesPerImage:256*w sourceSize:dim toTexture:tex destinationSlice:0 destinationLevel:0 destinationOrigin:zero];[b endEncoding];
 }else{
 id<MTLComputeCommandEncoder>ce=[cb computeCommandEncoder];[ce setComputePipelineState:pipe];[ce setTexture:tex atIndex:0];[ce dispatchThreads:dim threadsPerThreadgroup:MTLSizeMake(4,4,1)];[ce endEncoding];}
 stats(&p1,NULL,NULL,NULL);finish(cb);
 memset(out.contents,0,16384);
 cb=[q commandBuffer];id<MTLBlitCommandEncoder>bl=[cb blitCommandEncoder];
 [bl copyFromTexture:tex sourceSlice:0 sourceLevel:0 sourceOrigin:zero sourceSize:dim toBuffer:out destinationOffset:0 destinationBytesPerRow:256 destinationBytesPerImage:256*w];[bl endEncoding];stats(&p2,&fl,NULL,NULL);finish(cb);
 int good=0;for(int y=0;y<w;y++)for(int x=0;x<w;x++)good+=((uint32_t*)out.contents)[64*y+x]==UINT32_MAX;
 if(good!=w*w)bad++;
 if(i<0)printf("fmt=%s w=%d op=%s before=%llu write=%llu read=%llu good=%d total=%d\n",hdr?"l10r":"BGRA",w,mode==0?"render":mode==1?"blit":"compute",p0,p1,p2,good,w*w);
 }}
 report(2000);printf("bad_cases=%d\n",bad);return bad!=0;
}}
