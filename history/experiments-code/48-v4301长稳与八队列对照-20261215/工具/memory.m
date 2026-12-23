#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <mach/mach.h>
#include <malloc/malloc.h>
#include <assert.h>
#include <unistd.h>
#include <time.h>
enum {K=96, N=12};
static __weak id watched[K],stores[K];
static uint64_t now(void){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);}
static void snap(id<MTLDevice>d,int seq,const char*phase){
    int tex=0,heaps=0;
    @autoreleasepool{
        for(int j=0;j<K;j++){tex+=watched[j]!=nil;heaps+=stores[j]!=nil;}
    }
    task_vm_info_data_t info={0};
    mach_msg_type_number_t len=TASK_VM_INFO_COUNT;
    assert(task_info(mach_task_self(),TASK_VM_INFO,(task_info_t)&info,&len)==KERN_SUCCESS);
    malloc_statistics_t stats={0};malloc_zone_statistics(NULL,&stats);
    printf("MEM seq=%d phase=%s time=%llu gpu=%lu rss=%llu footprint=%llu malloc=%lu blocks=%u textures=%d heaps=%d\n",
           seq,phase,now(),d.currentAllocatedSize,info.resident_size,info.phys_footprint,stats.size_in_use,stats.blocks_in_use,tex,heaps);
    fflush(stdout);
}
static void run(id<MTLDevice>d,id<MTLCommandQueue>q,int seq){
    const int widths[]={256,32,128,256,64,320,32,128,256,32,128,256};
    int w=widths[seq%12],h=w==320?180:w,b=(seq/12+seq)%2,pitch=(w*4+255)&~255,sz=pitch*h;
    BOOL enabled=getenv("V9MTL_RESOLVE_HEAP")!=NULL;
    MTLTextureDescriptor*td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:b?MTLPixelFormatBGRA8Unorm:MTLPixelFormatRGBA8Unorm width:w height:h mipmapped:NO];
    td.storageMode=MTLStorageModePrivate;td.usage=MTLTextureUsageRenderTarget|MTLTextureUsageShaderRead;
    NSMutableArray*targets=[NSMutableArray new];
    for(int turn=0;turn<3;turn++)@autoreleasepool{
        [targets removeAllObjects];
        dispatch_apply(8,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^(size_t j){@autoreleasepool{
            MTLTextureDescriptor*local=[td copy];
            for(int k=0;k<K/8;k++){
                id<MTLTexture> t=[d newTextureWithDescriptor:local];assert(t && (t.heap!=nil)==enabled);
                if(enabled)assert(t.heap.hazardTrackingMode==MTLHazardTrackingModeTracked);
                @synchronized(targets){[targets addObject:t];}
            }
        }});
        assert(targets.count==K);
    }
    NSMutableSet*seen=[NSMutableSet new];
    for(int j=0;j<K;j++){
        id<MTLTexture> t=targets[j];watched[j]=t;stores[j]=t.heap;
        if(enabled)[seen addObject:[NSValue valueWithNonretainedObject:t.heap]];
    }
    if(enabled)assert(seen.count==K);
    td.textureType=MTLTextureType2DMultisample;td.sampleCount=4;
    id<MTLTexture>multi=[d newTextureWithDescriptor:td];
    id<MTLBuffer>buf=[d newBufferWithLength:sz*N options:MTLResourceStorageModeShared];
    assert(multi&&buf);
    snap(d,seq,"live");
    int bad=0,checks=0;
    for(int r=0;r<2;r++)@autoreleasepool{
        id<MTLCommandBuffer>cb=[q commandBuffer];
        for(int j=0;j<N;j++){
            if(r&&j%2)continue;
            MTLRenderPassDescriptor*pass=[MTLRenderPassDescriptor renderPassDescriptor];
            pass.colorAttachments[0].texture=multi;
            pass.colorAttachments[0].resolveTexture=targets[(j*7+seq)%K];
            pass.colorAttachments[0].loadAction=MTLLoadActionClear;
            pass.colorAttachments[0].storeAction=MTLStoreActionMultisampleResolve;
            pass.colorAttachments[0].clearColor=MTLClearColorMake((j*19+r)/255.,(255-j*7)/255.,r,1);
            id<MTLRenderCommandEncoder>e=[cb renderCommandEncoderWithDescriptor:pass];assert(e);[e endEncoding];
        }
        id<MTLBlitCommandEncoder>be=[cb blitCommandEncoder];assert(be);
        for(int j=0;j<N;j++)[be copyFromTexture:targets[(j*7+seq)%K] sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(w,h,1) toBuffer:buf destinationOffset:j*sz destinationBytesPerRow:pitch destinationBytesPerImage:sz];
        [be endEncoding];[cb commit];[cb waitUntilCompleted];assert(!cb.error&&cb.status==MTLCommandBufferStatusCompleted);
        for(int j=0;j<N;j++)for(int y=0;y<h;y++)for(int x=0;x<w;x++){
            int a=r&&!(j%2);
            unsigned char*p=(unsigned char*)buf.contents+sz*j+y*pitch+x*4;
            bad+=p[b?2:0]!=j*19+a||p[1]!=255-j*7||p[b?0:2]!=a*255||p[3]!=255;checks++;
        }
    }
    printf("DRAW seq=%d w=%d h=%d bgra=%d new=288 pixels=%d wrong=%d\n",seq,w,h,b,checks,bad);
    fflush(stdout);
}
int main(){@autoreleasepool{
    id<MTLDevice>d=MTLCreateSystemDefaultDevice();
    id<MTLCommandQueue>q=[d newCommandQueue];assert(q&&[d supportsTextureSampleCount:4]);
    printf("START pid=%d opt=%d\n",getpid(),getenv("V9MTL_RESOLVE_HEAP")!=NULL);
    snap(d,-1,"base");
    int seq;char cmd;
    while(scanf(" %c%d",&cmd,&seq)==2){
        if(cmd=='Q'){snap(d,seq,"final");return 0;}
        if(cmd=='R'){@autoreleasepool{run(d,q,seq);}snap(d,seq,"free");}
        else if(cmd=='I')snap(d,seq,"idle");
        else if(cmd=='L')snap(d,seq,"late");
        else return 4;
    }
    return 0;
}}
