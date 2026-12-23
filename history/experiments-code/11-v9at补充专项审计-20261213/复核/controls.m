#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <VideoToolbox/VideoToolbox.h>
#import <objc/runtime.h>
#include <dlfcn.h>
#include <math.h>
#include <stdio.h>
#include <unistd.h>
static int ready(void){
 void *h=dlopen("/Library/GPUBundles/V9AV1/libv9av1_autoload.dylib",RTLD_NOLOAD|RTLD_LAZY);
 if(h)dlclose(h);
 return h!=NULL;
}
static void probe(const char *when){
 int prior=ready();
 int av=VTIsHardwareDecodeSupported(kCMVideoCodecType_AV1);
 int hevc=VTIsHardwareDecodeSupported(kCMVideoCodecType_HEVC);
 printf("stage=%s loader_before=%d av1=%d hevc=%d loader_after=%d\n",when,prior,av,hevc,ready());
}
static id<MTLTexture> make(id<MTLDevice>d, MTLPixelFormat fmt){
 MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:fmt width:128 height:128 mipmapped:NO];
 td.storageMode=MTLStorageModePrivate;td.usage=MTLTextureUsageRenderTarget|MTLTextureUsageShaderRead;
 return [d newTextureWithDescriptor:td];
}
static void finish(id<MTLCommandBuffer> c){
 [c commit];[c waitUntilCompleted];if(c.status!=MTLCommandBufferStatusCompleted)exit(3);
}
int main(int argc,char **argv){@autoreleasepool{
 if(argc<2){probe("cold");usleep(350000);probe("delay");}
 id<MTLDevice> dev=MTLCreateSystemDefaultDevice();if(!dev)return 2;
 probe("metal"); id<MTLCommandQueue>q=[dev newCommandQueue];probe("queue");
 if(argc<3)return 0;
 const char *selname="newTextureWithDescriptor:";
 Dl_info di={0};if(dladdr((void *)class_getMethodImplementation(object_getClass(dev),sel_registerName(selname)),&di))
  printf("device_texture_provider=%s\n",di.dli_fname);
 id<MTLTexture>z=make(dev,MTLPixelFormatDepth32Float),color=make(dev,MTLPixelFormatR32Float);
 if(!z||!color||!q)return 4;
 NSError *error=nil;
 NSString *source=@"#include <metal_stdlib>\nusing namespace metal;\nkernel void compare(depth2d<float,access::read> d[[texture(0)]],texture2d<float,access::read> c[[texture(1)]],device float2 *o[[buffer(0)]],uint2 p[[thread_position_in_grid]]) {o[p.y*128+p.x]=float2(d.read(p),c.read(p).r);}";
 id<MTLLibrary>lib=[dev newLibraryWithSource:source options:nil error:&error];
 id<MTLComputePipelineState>pipe=lib?[dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"compare"] error:&error]:nil;
 if(!pipe){NSLog(@"%@",error);return 5;}
 id<MTLBuffer>b=[dev newBufferWithLength:128*128*8 options:MTLResourceStorageModeShared];
 for(int i=0;i<6;i++)@autoreleasepool{
  float v=(i%3+1)*0.25f; memset(b.contents,0xff,b.length);
  id<MTLCommandBuffer>cb=[q commandBuffer];
  MTLRenderPassDescriptor *r=[MTLRenderPassDescriptor renderPassDescriptor];
  r.colorAttachments[0].texture=color;r.colorAttachments[0].loadAction=MTLLoadActionClear;r.colorAttachments[0].storeAction=MTLStoreActionStore;r.colorAttachments[0].clearColor=MTLClearColorMake(v,0,0,1);
  r.depthAttachment.texture=z;r.depthAttachment.loadAction=MTLLoadActionClear;r.depthAttachment.storeAction=MTLStoreActionStore;r.depthAttachment.clearDepth=v;
  id<MTLRenderCommandEncoder>enc=[cb renderCommandEncoderWithDescriptor:r];if(!enc)return 6;[enc endEncoding];
  if(i>=3){finish(cb);cb=[q commandBuffer];}
  id<MTLComputeCommandEncoder>ce=[cb computeCommandEncoder];if(!ce)return 7;[ce setComputePipelineState:pipe];[ce setTexture:z atIndex:0];[ce setTexture:color atIndex:1];[ce setBuffer:b offset:0 atIndex:0];
  [ce dispatchThreads:MTLSizeMake(128,128,1) threadsPerThreadgroup:MTLSizeMake(8,8,1)];[ce endEncoding];finish(cb);
  float *p=b.contents;int zd=0,co=0;for(int j=0;j<128*128;j++){zd+=fabsf(p[2*j]-v)<.0001;co+=fabsf(p[2*j+1]-v)<.0001;}
  printf("split_cb=%d expected=%.2f depth_good=%d color_good=%d total=16384\n",i>=3,v,zd,co);
 }
 return 0;
}}
