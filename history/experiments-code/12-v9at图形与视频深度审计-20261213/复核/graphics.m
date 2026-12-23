#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <stdio.h>
static id<MTLDevice>d;static id<MTLCommandQueue>q;static id<MTLLibrary>lib;
static void finish(id<MTLCommandBuffer>c){
 [c commit];[c waitUntilCompleted];if(c.status!=MTLCommandBufferStatusCompleted){NSLog(@"cmd error %@",c.error);exit(4);}
}
static void check(id<MTLTexture>t,int level,int slice,int channels,int expected,int tol,const char*op,int samples,int variant){
 int w=MAX(1,(int)t.width>>level),h=MAX(1,(int)t.height>>level),step=(w*channels+255)&~255;
 id<MTLBuffer>out=[d newBufferWithLength:step*h options:MTLResourceStorageModeShared];if(!out)exit(3);
 memset(out.contents,0xcd,out.length);id<MTLCommandBuffer>c=[q commandBuffer];
 id<MTLBlitCommandEncoder>b=[c blitCommandEncoder];if(!b)exit(6);
 [b copyFromTexture:t sourceSlice:slice sourceLevel:level sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(w,h,1) toBuffer:out destinationOffset:0 destinationBytesPerRow:step destinationBytesPerImage:step*h];[b endEncoding];finish(c);
 int bad=0,lo=255,hi=0,bada=0,x0=-1,y0=-1;
 for(int y=0;y<h;y++)for(int x=0;x<w;x++){
  uint8_t*p=(uint8_t*)out.contents+y*step+x*channels;int ok=1;
  for(int k=0;k<MIN(3,channels);k++){lo=MIN(lo,p[k]);hi=MAX(hi,p[k]);if(abs((int)p[k]-expected)>tol)ok=0;}
  if(channels==4&&p[3]!=255){bada++;ok=0;}
  if(!ok){if(!bad){x0=x;y0=y;}bad++;}
 }
 printf("%s,%lu,%lu,%lu,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d\n",op,(unsigned long)t.pixelFormat,(unsigned long)t.width,(unsigned long)t.height,samples,variant,slice,level,w,h,expected,tol,lo,hi,bad,bada,x0,y0,w*h);
}
static void mip(int w,int h,MTLPixelFormat fmt,int layers,int checker){
 int ch=fmt==MTLPixelFormatR8Unorm?1:4,step=(w*ch+255)&~255;
 MTLTextureDescriptor*td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:fmt width:w height:h mipmapped:YES];td.storageMode=MTLStorageModePrivate;td.usage=MTLTextureUsageShaderRead|MTLTextureUsageRenderTarget;
 if(layers>1){td.textureType=MTLTextureType2DArray;td.arrayLength=layers;}
 id<MTLTexture>t=[d newTextureWithDescriptor:td];if(!t)exit(5);
 id<MTLBuffer>src=[d newBufferWithLength:step*h*layers options:MTLResourceStorageModeShared];if(!src)exit(5);
 id<MTLCommandBuffer>c=[q commandBuffer];id<MTLBlitCommandEncoder>b=[c blitCommandEncoder];
 for(int sl=0;sl<layers;sl++){
  for(int y=0;y<h;y++)for(int x=0;x<w;x++){
   uint8_t*p=(uint8_t*)src.contents+(sl*h+y)*step+x*ch;
   for(int k=0;k<ch;k++)p[k]=k==3?255:checker?(((x+y)&1)*255):64+sl*64;
  }
  [b copyFromBuffer:src sourceOffset:sl*h*step sourceBytesPerRow:step sourceBytesPerImage:step*h sourceSize:MTLSizeMake(w,h,1) toTexture:t destinationSlice:sl destinationLevel:0 destinationOrigin:MTLOriginMake(0,0,0)];
 }
 [b endEncoding];finish(c);
 c=[q commandBuffer];b=[c blitCommandEncoder];[b generateMipmapsForTexture:t];[b endEncoding];finish(c);
 for(int sl=0;sl<layers;sl++)for(int lv=checker?1:0;lv<t.mipmapLevelCount;lv++)@autoreleasepool{
  int v=checker?(fmt==MTLPixelFormatRGBA8Unorm_sRGB?188:128):64+sl*64;
  check(t,lv,sl,ch,v,lv?2:0,"mip",1,checker);
 }
}
static void resolve(int w,int h,int n,MTLPixelFormat fmt,int varying){
 MTLTextureDescriptor*td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:fmt width:w height:h mipmapped:NO];td.storageMode=MTLStorageModePrivate;td.usage=MTLTextureUsageShaderRead|MTLTextureUsageRenderTarget;
 id<MTLTexture>t=[d newTextureWithDescriptor:td];td.usage=MTLTextureUsageRenderTarget;td.textureType=MTLTextureType2DMultisample;td.sampleCount=n;
 id<MTLTexture>ms=[d newTextureWithDescriptor:td];if(!t||!ms)exit(7);
 MTLRenderPipelineDescriptor*pd=[MTLRenderPipelineDescriptor new];pd.vertexFunction=[lib newFunctionWithName:@"vtx"];pd.fragmentFunction=[lib newFunctionWithName:varying?@"sampleColor":@"solid"];pd.colorAttachments[0].pixelFormat=fmt;pd.rasterSampleCount=n;
 NSError*err=nil;id<MTLRenderPipelineState>pipe=[d newRenderPipelineStateWithDescriptor:pd error:&err];
 if(!pipe){NSLog(@"%@",err);exit(8);}
 MTLRenderPassDescriptor*r=[MTLRenderPassDescriptor renderPassDescriptor];r.colorAttachments[0].texture=ms;r.colorAttachments[0].resolveTexture=t;r.colorAttachments[0].loadAction=MTLLoadActionDontCare;r.colorAttachments[0].storeAction=MTLStoreActionMultisampleResolve;
 id<MTLCommandBuffer>c=[q commandBuffer];id<MTLRenderCommandEncoder>re=[c renderCommandEncoderWithDescriptor:r];if(!re)exit(9);
 [re setRenderPipelineState:pipe];[re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];[re endEncoding];finish(c);
 check(t,0,0,4,varying?128:64,1,"resolve",n,varying);
}
int main(int argc,char**argv){@autoreleasepool{
 setbuf(stdout,NULL);d=MTLCreateSystemDefaultDevice();q=[d newCommandQueue];if(!d||!q)return 2;NSError*err=nil;
 NSString*src=@"#include <metal_stdlib>\nusing namespace metal;\nvertex float4 vtx(uint i[[vertex_id]]){return float4(i==1?3.0:-1.0,i==2?3.0:-1.0,0,1);} fragment float4 solid(){return float4(.25,.25,.25,1);} fragment float4 sampleColor(uint i[[sample_id]]){float v=float(i&1u);return float4(v,v,v,1);}";
 lib=[d newLibraryWithSource:src options:nil error:&err];if(!lib){NSLog(@"%@",err);return 2;}
 printf("op,format,width,height,samples,variant,slice,level,w,h,expected,tol,min,max,bad,bad_alpha,x0,y0,pixels\n");
 int ws[]={4,5,32,65,127,128,257,640},hs[]={4,5,16,33,65,128,129,360};
 if(argc<2){
 MTLPixelFormat fmt[]={MTLPixelFormatR8Unorm,MTLPixelFormatBGRA8Unorm,MTLPixelFormatRGBA8Unorm_sRGB};
 for(int i=0;i<3;i++)for(int j=0;j<8;j++)@autoreleasepool{
 mip(ws[j],hs[j],fmt[i],1,0);
 if(j==3||j==5)mip(ws[j],hs[j],fmt[i],3,0);
 if(j==5)mip(ws[j],hs[j],fmt[i],1,1);}
 }else{
 for(int n=2;n<=8;n*=2)if([d supportsTextureSampleCount:n])for(int i=0;i<2;i++)for(int j=0;j<8;j++)for(int v=0;v<2;v++)@autoreleasepool{resolve(ws[j],hs[j],n,i?MTLPixelFormatRGBA8Unorm:MTLPixelFormatBGRA8Unorm,v);}
 }
}}
