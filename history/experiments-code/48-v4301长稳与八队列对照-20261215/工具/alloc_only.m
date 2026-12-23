#include <dlfcn.h>
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <mach/mach.h>
#include <malloc/malloc.h>
#include <assert.h>
#include <unistd.h>
#include <time.h>
enum {K=96, N=12};
static __weak id watched[K],stores[K],shared,source;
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
    printf("MEM seq=%d phase=%s time=%llu gpu=%lu rss=%llu footprint=%llu malloc=%lu blocks=%u textures=%d heaps=%d shared=%d source=%d\n",
           seq,phase,now(),d.currentAllocatedSize,info.resident_size,info.phys_footprint,stats.size_in_use,stats.blocks_in_use,tex,heaps,shared!=nil,source!=nil);
    fflush(stdout);
}
static void run(id<MTLDevice>d,int seq){
    const int widths[]={256,32,128,256,64,320,32,128,256,32,128,256};
    int w=widths[seq%12],h=w==320?180:w,b=(seq/12+seq)%2,pitch=(w*4+255)&~255,sz=pitch*h;
    BOOL enabled=getenv("V9MTL_RESOLVE_HEAP")!=NULL;
    if(getenv("BUFFER_CONTROL")){
        if(seq<48){
            id<MTLBuffer> buf=[d newBufferWithLength:sz*N options:MTLResourceStorageModeShared];
            assert(buf);shared=buf;
            memset(buf.contents,seq,sz*N);
            snap(d,seq,"live");
            printf("BUFFER seq=%d bytes=%d\n",seq,sz*N);
        }
        return;
    }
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
    assert(multi);source=multi;
    snap(d,seq,"live");
    printf("BATCH seq=%d w=%d h=%d bgra=%d new=288\n",seq,w,h,b);
}
int main(){@autoreleasepool{
    id<MTLDevice>d=MTLCreateSystemDefaultDevice();
    assert(d&&[d supportsTextureSampleCount:4]);
    void *handle=dlopen(getenv("DYLD_INSERT_LIBRARIES"),RTLD_NOLOAD|RTLD_LAZY);
    assert(handle);
    void (*queue)(void)=dlsym(handle,"v9mtlinitfix_ensure_installed");
    void (*depth)(void)=dlsym(handle,"v9depthfix_ensure_installed");
    void (*stats)(uint64_t*,uint64_t*,int*,int*)=dlsym(handle,"v9depthfix_get_stats");
    assert(queue&&depth&&stats);
    queue();depth();
    int installed=0,failed=0;stats(NULL,NULL,&installed,&failed);
    assert(installed&&!failed);
    printf("START pid=%d opt=%d\n",getpid(),getenv("V9MTL_RESOLVE_HEAP")!=NULL);
    snap(d,-1,"base");
    int seq;char cmd;
    while(scanf(" %c%d",&cmd,&seq)==2){
        if(cmd=='Q'){snap(d,seq,"final");return 0;}
        if(cmd=='R'){@autoreleasepool{run(d,seq);}snap(d,seq,"free");}
        else if(cmd=='I')snap(d,seq,"idle");
        else if(cmd=='L')snap(d,seq,"late");
        else return 4;
    }
    return 0;
}}
