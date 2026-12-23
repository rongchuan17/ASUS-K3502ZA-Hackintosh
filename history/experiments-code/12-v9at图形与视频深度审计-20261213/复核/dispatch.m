#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <stdio.h>
static void finish(id<MTLCommandBuffer>c){[c commit];[c waitUntilCompleted];if(c.status!=MTLCommandBufferStatusCompleted){NSLog(@"%@",c.error);exit(3);}}
int main(){@autoreleasepool{
 setbuf(stdout,NULL);id<MTLDevice>d=MTLCreateSystemDefaultDevice();id<MTLCommandQueue>q=[d newCommandQueue];
 NSString *src=@"#include <metal_stdlib>\nusing namespace metal;\n"
 "kernel void prep(device uint* arg[[buffer(0)]],constant uint& groups[[buffer(1)]]){arg[0]=groups;arg[1]=1;arg[2]=1;}"
 "kernel void work(device uint* res[[buffer(0)]],device atomic_uint* hist[[buffer(1)]],constant uint& seed[[buffer(2)]],uint g[[threadgroup_position_in_grid]],uint j[[thread_index_in_threadgroup]],uint i[[thread_position_in_grid]],uint n[[threads_per_threadgroup]]){threadgroup uint data[256];uint z=i*7u+seed;data[j]=z;atomic_fetch_add_explicit(hist+(z%17u),1u,memory_order_relaxed);threadgroup_barrier(mem_flags::mem_threadgroup);for(uint k=n/2;k>0;k>>=1){if(j<k)data[j]+=data[j+k];threadgroup_barrier(mem_flags::mem_threadgroup);}if(!j)res[g]=data[0];}";
 NSError *err=nil;id<MTLLibrary>lib=[d newLibraryWithSource:src options:nil error:&err];if(!lib){NSLog(@"%@",err);return 4;}
 id<MTLComputePipelineState>prep=[d newComputePipelineStateWithFunction:[lib newFunctionWithName:@"prep"] error:&err],work=[d newComputePipelineStateWithFunction:[lib newFunctionWithName:@"work"] error:&err];
 if(!prep||!work||!q){NSLog(@"%@",err);return 5;}
 printf("mode,n,groups,trial,bad_reductions,bad_histogram,extra_results,bad_arguments\n");
 unsigned groupsizes[]={1,3,17,129,1025};
 for(int mode=0;mode<4;mode++)for(unsigned n=32;n<=256&&n<=work.maxTotalThreadsPerThreadgroup;n*=2)for(int k=0;k<5;k++)for(unsigned trial=0;trial<3;trial++)@autoreleasepool{
 unsigned groups=groupsizes[k],seed=trial*99+17;
 id<MTLBuffer>res=[d newBufferWithLength:1026*4 options:MTLResourceStorageModeShared],hist=[d newBufferWithLength:17*4 options:MTLResourceStorageModeShared],arg=[d newBufferWithLength:16 options:MTLResourceStorageModeShared];if(!res||!arg||!hist)return 6;
 memset(res.contents,0xff,res.length);memset(hist.contents,0,hist.length);uint32_t *args=arg.contents;args[0]=mode==1?groups:1;args[1]=args[2]=1;
 id<MTLCommandBuffer>c=[q commandBuffer];if(mode>=2){
 id<MTLComputeCommandEncoder>a=[c computeCommandEncoder];[a setComputePipelineState:prep];[a setBuffer:arg offset:0 atIndex:0];[a setBytes:&groups length:4 atIndex:1];[a dispatchThreadgroups:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];[a endEncoding];
 if(mode==3){finish(c);c=[q commandBuffer];}}
 id<MTLComputeCommandEncoder>ce=[c computeCommandEncoder];[ce setComputePipelineState:work];[ce setBuffer:res offset:0 atIndex:0];[ce setBuffer:hist offset:0 atIndex:1];[ce setBytes:&seed length:4 atIndex:2];
 if(mode)[ce dispatchThreadgroupsWithIndirectBuffer:arg indirectBufferOffset:0 threadsPerThreadgroup:MTLSizeMake(n,1,1)];
 else [ce dispatchThreadgroups:MTLSizeMake(groups,1,1) threadsPerThreadgroup:MTLSizeMake(n,1,1)];
 [ce endEncoding];finish(c);
 unsigned counts[17]={0};uint32_t*r=res.contents,*p=hist.contents;int bad=0,badh=0,extra=0;
 for(unsigned i=0;i<groups;i++){unsigned v=0;for(unsigned j=0;j<n;j++){unsigned z=(i*n+j)*7u+seed;counts[z%17]++;v+=z;}bad+=v!=r[i];}
 for(int i=0;i<17;i++)badh+=counts[i]!=p[i];
 for(int i=groups;i<1026;i++)extra+=r[i]!=UINT32_MAX;
 printf("%d,%u,%u,%u,%d,%d,%d,%d\n",mode,n,groups,trial,bad,badh,extra,mode&&(args[0]!=groups||args[1]!=1||args[2]!=1));
 }
}}
