#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <stdio.h>
static id<MTLDevice> d;static id<MTLCommandQueue>q;static id<MTLComputePipelineState>computePSO;
static void finish(id<MTLCommandBuffer>c){[c commit];[c waitUntilCompleted];if(c.status!=MTLCommandBufferStatusCompleted){NSLog(@"%@",c.error);exit(3);}}
static void check(int w,int h,MTLPixelFormat fmt,int generate,int reference){
 MTLTextureDescriptor*td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:fmt width:w height:h mipmapped:YES];
 td.storageMode=MTLStorageModePrivate;td.usage=MTLTextureUsageShaderRead|MTLTextureUsageRenderTarget;
 id<MTLTexture>t=[d newTextureWithDescriptor:td];int n=(int)t.mipmapLevelCount;
 if(!t||n<2)exit(4);
 int ch=fmt==MTLPixelFormatR8Unorm?1:4;
 id<MTLBuffer>src=[d newBufferWithLength:256*h*n options:MTLResourceStorageModeShared],out=[d newBufferWithLength:256*n options:MTLResourceStorageModeShared],read=[d newBufferWithLength:16*n options:MTLResourceStorageModeShared];
 if(!out||!src||!read)exit(5);
 memset(out.contents,0xcc,out.length);memset(read.contents,0xff,read.length);
 id<MTLCommandBuffer>c=[q commandBuffer];id<MTLBlitCommandEncoder>b=[c blitCommandEncoder];
 for(int lv=0;lv<n;lv++){
  int v=generate&&lv?17:reference;
  memset((uint8_t*)src.contents+256*h*lv,v,256*h);
  [b copyFromBuffer:src sourceOffset:256*h*lv sourceBytesPerRow:256 sourceBytesPerImage:256*h sourceSize:MTLSizeMake(MAX(1,w>>lv),MAX(1,h>>lv),1) toTexture:t destinationSlice:0 destinationLevel:lv destinationOrigin:MTLOriginMake(0,0,0)];
 }
 [b endEncoding];finish(c);
 if(generate){c=[q commandBuffer];b=[c blitCommandEncoder];[b generateMipmapsForTexture:t];[b endEncoding];finish(c);}
 c=[q commandBuffer];id<MTLComputeCommandEncoder>ce=[c computeCommandEncoder];
 [ce setComputePipelineState:computePSO];[ce setTexture:t atIndex:0];[ce setBuffer:read offset:0 atIndex:0];[ce dispatchThreads:MTLSizeMake(n,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];[ce endEncoding];finish(c);
 c=[q commandBuffer];b=[c blitCommandEncoder];
 for(int lv=0;lv<n;lv++){
 [b copyFromTexture:t sourceSlice:0 sourceLevel:lv sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(1,1,1) toBuffer:out destinationOffset:256*lv destinationBytesPerRow:256 destinationBytesPerImage:256];
 }[b endEncoding];finish(c);
 for(int lv=0;lv<n;lv++){
  uint8_t*bl=(uint8_t*)out.contents+lv*256;uint32_t*co=(uint32_t*)read.contents+lv*4;
  int badB=0,badC=0;for(int i=0;i<ch;i++){badB+=abs(bl[i]-reference)>1;badC+=co[i]>255||abs((int)co[i]-reference)>1;}
  printf("%d,%d,%d,%d,%d,%d,%d,%d,%d,%u,%d,%d\n",w,h,(int)fmt,generate,reference,lv,MAX(1,w>>lv),MAX(1,h>>lv),bl[0],co[0],badB,badC);
 }
}
int main(void){@autoreleasepool{
 setbuf(stdout,NULL);d=MTLCreateSystemDefaultDevice();q=[d newCommandQueue];
 NSString*src=@"#include <metal_stdlib>\nusing namespace metal;\nkernel void m(texture2d<float,access::read> t[[texture(0)]],device uint4*out[[buffer(0)]],uint l[[thread_position_in_grid]]){out[l]=uint4(round(t.read(uint2(0),l)*255.0));}";
 NSError*err=nil;id<MTLLibrary>lib=[d newLibraryWithSource:src options:nil error:&err];computePSO=lib?[d newComputePipelineStateWithFunction:[lib newFunctionWithName:@"m"] error:&err]:nil;
 if(!q||!computePSO){NSLog(@"%@",err);return 2;}
 printf("width,height,fmt,gen,expected,level,w,h,blit,compute,bad_blit,bad_compute\n");
 int dims[]={1,2,3,4,5,6,7,8,9,16,32};
 MTLPixelFormat formats[]={MTLPixelFormatR8Unorm,MTLPixelFormatBGRA8Unorm,MTLPixelFormatRGBA8Unorm};
 for(int i=0;i<11;i++)for(int j=0;j<11;j++)if(i||j)for(int k=0;k<3;k++)for(int g=0;g<2;g++)@autoreleasepool{check(dims[i],dims[j],formats[k],g,87);}
 for(int k=0;k<3;k++)for(int j=0;j<3;j++)for(int g=0;g<2;g++)@autoreleasepool{check(4,4,formats[k],g,42+73*j);}
}}
