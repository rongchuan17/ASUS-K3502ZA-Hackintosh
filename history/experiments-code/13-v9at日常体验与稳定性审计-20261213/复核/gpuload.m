#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>
#include <stdio.h>
#include <unistd.h>
int main(){@autoreleasepool{
 setbuf(stdout,NULL);id<MTLDevice>d=MTLCreateSystemDefaultDevice();id<MTLCommandQueue>q=[d newCommandQueue];
 NSString*src=@"#include <metal_stdlib>\nusing namespace metal;\nkernel void shade(device float4 *dst[[buffer(0)]],constant float &seed[[buffer(1)]],uint i[[thread_position_in_grid]]){ float4 v=fract(float4(.17,.35,.71,.33)*float(i%4096)+seed);for(uint n=0;n<96;n++)v=fract(v*v.wxyz+float4(.19,.23,.47,.53));dst[i]=v;}";
 NSError *err=nil;id<MTLLibrary>lib=[d newLibraryWithSource:src options:nil error:&err];
 id<MTLComputePipelineState>ps=lib?[d newComputePipelineStateWithFunction:[lib newFunctionWithName:@"shade"] error:&err]:nil;if(!ps||!q){NSLog(@"%@",err);return 2;}
 unsigned n=1024*512;id<MTLBuffer>out=[d newBufferWithLength:n*16 options:MTLResourceStorageModeShared];if(!out)return 3;
 printf("phase,seq,wall,submit,finish,gpu_start,gpu_end,x\n");int i=0;
 for(int p=0;p<4;p++){
 double start=CACurrentMediaTime();
 if(p==0||p==3){printf("%d,-1,%.6f,%.9f,0,0,0,0\n",p,NSDate.date.timeIntervalSince1970,start);sleep(3);continue;}
 while(CACurrentMediaTime()-start<8)@autoreleasepool{
 id<MTLCommandBuffer>c=[q commandBuffer];id<MTLComputeCommandEncoder>a=[c computeCommandEncoder];float seed=(i%100)*.01;
 [a setComputePipelineState:ps];[a setBuffer:out offset:0 atIndex:0];[a setBytes:&seed length:4 atIndex:1];[a dispatchThreads:MTLSizeMake(n,1,1) threadsPerThreadgroup:MTLSizeMake(128,1,1)];[a endEncoding];
 double wall=NSDate.date.timeIntervalSince1970;double t=CACurrentMediaTime();[c commit];[c waitUntilCompleted];double end=CACurrentMediaTime();if(c.status!=MTLCommandBufferStatusCompleted)return 4;
 float x=((float*)out.contents)[(i*17)%n];if(!isfinite(x)||x<0||x>=1)return 5;
 printf("%d,%d,%.6f,%.9f,%.9f,%.9f,%.9f,%.7f\n",p,i++,wall,t,end,c.GPUStartTime,c.GPUEndTime,x);
 if(end-t>.3)return 6;
 if(p==1)usleep(22000);
 }}
}}
