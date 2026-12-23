#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOSurface/IOSurface.h>
#include <stdio.h>
int main(int argc,char**argv){@autoreleasepool{
 setbuf(stdout,NULL);
 id<MTLDevice>d=MTLCreateSystemDefaultDevice();id<MTLCommandQueue>q=[d newCommandQueue];
 NSError *err=nil;
 id<MTLLibrary>lib=[d newLibraryWithSource:@"#include <metal_stdlib>\nusing namespace metal;\nvertex float4 vs(uint i[[vertex_id]]) {return float4(i==1?3.0:-1.0,i==2?3.0:-1.0,0,1);} fragment float4 fs(){return float4(0.0);} kernel void readback(texture2d<float,access::read> t [[texture(0)]],device uint* out[[buffer(0)]],uint2 p [[thread_position_in_grid]]){out[p.y*t.get_width()+p.x]=all(t.read(p)==float4(1,0,0,1))?1:0;}" options:nil error:&err];
 id<MTLComputePipelineState>pipe=lib?[d newComputePipelineStateWithFunction:[lib newFunctionWithName:@"readback"] error:&err]:nil;
 if(!q||!pipe){NSLog(@"%@",err);return 3;}
 MTLRenderPipelineDescriptor *pd=[MTLRenderPipelineDescriptor new];pd.vertexFunction=[lib newFunctionWithName:@"vs"];pd.fragmentFunction=[lib newFunctionWithName:@"fs"];pd.colorAttachments[0].pixelFormat=MTLPixelFormatBGRA8Unorm;
 id<MTLRenderPipelineState>rp=[d newRenderPipelineStateWithDescriptor:pd error:&err];if(!rp)return 10;
 int widths[]={1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,31,32,33,63,64,65,127,128,129,255,256,257,513,1919,1920,1921};
 printf("io,w,h,pitch,blit_bad,compute_bad,first_x,first_y,last_x,last_y,still_black\n");
 for(int io=0;io<2;io++)for(int i=0;i<sizeof(widths)/sizeof(int);i++)for(int j=0;j<3;j++)@autoreleasepool{
 int w=widths[i],h=j==0?(w>600?17:w):j==1?8:9,pitch=((4*w+255)/256)*256;
 id<MTLBuffer>out=[d newBufferWithLength:pitch*h options:MTLResourceStorageModeShared],check=[d newBufferWithLength:4*w*h options:MTLResourceStorageModeShared];
 if(!out||!check)return 4;
 MTLTextureDescriptor* td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:w height:h mipmapped:NO];
 td.storageMode=io?MTLStorageModeManaged:MTLStorageModePrivate;td.usage=MTLTextureUsageShaderWrite|MTLTextureUsageShaderRead|MTLTextureUsageRenderTarget;
 id<MTLTexture>tex;
 if(io){
 NSDictionary *props=@{(id)kIOSurfaceWidth:@(w),(id)kIOSurfaceHeight:@(h),(id)kIOSurfaceBytesPerElement:@4,(id)kIOSurfaceBytesPerRow:@(pitch),(id)kIOSurfaceAllocSize:@(pitch*h),(id)kIOSurfacePixelFormat:@((OSType)'BGRA')};
 IOSurfaceRef s=IOSurfaceCreate((__bridge CFDictionaryRef)props);if(!s)return 6;
 tex=[d newTextureWithDescriptor:td iosurface:s plane:0];CFRelease(s);
 }else tex=[d newTextureWithDescriptor:td];
 if(!tex)return 7;
 id<MTLCommandBuffer>cb=[q commandBuffer];MTLSize dim=MTLSizeMake(w,h,1);
 MTLRenderPassDescriptor*r=[MTLRenderPassDescriptor renderPassDescriptor];r.colorAttachments[0].texture=tex;r.colorAttachments[0].loadAction=MTLLoadActionClear;r.colorAttachments[0].storeAction=MTLStoreActionStore;r.colorAttachments[0].clearColor=MTLClearColorMake(1,0,0,1);
 r.colorAttachments[0].loadAction=MTLLoadActionDontCare;
 id<MTLRenderCommandEncoder>re=[cb renderCommandEncoderWithDescriptor:r];if(!re)return 11;
 {[re setRenderPipelineState:rp];[re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];}
 [re endEncoding];
 [cb commit];[cb waitUntilCompleted];if(cb.status!=MTLCommandBufferStatusCompleted)return 8;
 cb=[q commandBuffer];
 r.colorAttachments[0].loadAction=MTLLoadActionClear;r.colorAttachments[0].clearColor=MTLClearColorMake(1,0,0,1);
 id<MTLRenderCommandEncoder>cl=[cb renderCommandEncoderWithDescriptor:r];if(!cl)return 12;[cl endEncoding];
 [cb commit];[cb waitUntilCompleted];if(cb.status!=MTLCommandBufferStatusCompleted)return 13;
 memset(out.contents,0x55,pitch*h);
 cb=[q commandBuffer]; id<MTLComputeCommandEncoder>ce=[cb computeCommandEncoder];[ce setComputePipelineState:pipe];[ce setTexture:tex atIndex:0];[ce setBuffer:check offset:0 atIndex:0];[ce dispatchThreads:dim threadsPerThreadgroup:MTLSizeMake(4,4,1)];[ce endEncoding];
id<MTLBlitCommandEncoder>bl=[cb blitCommandEncoder];
 [bl copyFromTexture:tex sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:dim toBuffer:out destinationOffset:0 destinationBytesPerRow:pitch destinationBytesPerImage:pitch*h];[bl endEncoding];
 [cb commit];[cb waitUntilCompleted];if(cb.status!=MTLCommandBufferStatusCompleted)return 9;
 int white=0,b=0,c=0,fx=-1,fy=-1,lx=-1,ly=-1;
 for(int y=0;y<h;y++)for(int x=0;x<w;x++){
 white+=((uint32_t*)out.contents)[pitch/4*y+x]==0;int bad=((uint32_t*)out.contents)[pitch/4*y+x]!=0xffff0000U;int cd=((uint32_t*)check.contents)[w*y+x]!=1;
 if(bad||cd){if(fx==-1){fx=x;fy=y;}lx=x;ly=y;}b+=bad;c+=cd;}
 printf("%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d\n",io,w,h,pitch,b,c,fx,fy,lx,ly,white);
 }
}}
