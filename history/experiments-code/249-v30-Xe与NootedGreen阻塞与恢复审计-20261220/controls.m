#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOSurface/IOSurface.h>
#include <dlfcn.h>
#include <stdio.h>
#include <time.h>
typedef void(*V49)(uint64_t*,uint64_t*,uint64_t*,uint64_t*,uint64_t*,uint64_t*,int*,int*);
typedef void(*V410)(uint64_t*,uint64_t*);
static uint64_t now(void){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);}
int main(int argc,char **argv){@autoreleasepool{
    id<MTLDevice> d=MTLCreateSystemDefaultDevice(); if(!d)return 2;
    void *h=dlopen("/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib",RTLD_NOW|RTLD_NOLOAD);
    if(!h)return 3;
    V49 counters=dlsym(h,"v9hdr10sync_get_v49_stats");
    V410 rb=dlsym(h,"v9hdr10sync_get_v410_stats");
    if(!counters||!rb)return 4;
    printf("process controls rb_off=%d cg_off=%d sched_off=%d\n",!!getenv("V9RENDERBOX_SYNC_DISABLE"),!!getenv("V9CGIOSURF_SYNC_DISABLE"),!!getenv("V9SCHED_SYNC_DISABLE"));
    int kind=argc>1?atoi(argv[1]):0;
    id<MTLSharedEvent> ready=nil;
    if(kind==2){ready=[d newSharedEvent]; if(!ready)return 10; ready.signaledValue=1;}
    printf("variant=%d\n",kind);
    IOSurfaceRef surf=IOSurfaceCreate((__bridge CFDictionaryRef)@{(id)kIOSurfaceWidth:@128,(id)kIOSurfaceHeight:@128,(id)kIOSurfacePixelFormat:@(0x42475241u),(id)kIOSurfaceBytesPerElement:@4});
    if(!surf)return 5;
    MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:128 height:128 mipmapped:NO];
    td.storageMode=MTLStorageModeManaged; td.usage=MTLTextureUsageRenderTarget;
    id<MTLTexture> tex=kind==1?[d newTextureWithDescriptor:td]:[d newTextureWithDescriptor:td iosurface:surf plane:0]; if(!tex)return 6;
    NSArray *names=@[@"app.control",@"app.schedule",@"RenderBox",@"com.apple.coreanimation.CGIOSurfaceContext"];
    for(int mode=0;mode<4;mode++){
        id<MTLCommandQueue> q=[d newCommandQueue];q.label=names[mode];
        for(int i=0;i<4;i++)@autoreleasepool{
            int budget=i==0?25:80;
            uint64_t r0,r1,s0,s1,c0,c1;
            counters(&c0,NULL,&s0,NULL,NULL,NULL,NULL,NULL);rb(&r0,NULL);
            id<MTLCommandBuffer> cb=[q commandBuffer];
            if(kind==2)[cb encodeWaitForEvent:ready value:1];
            MTLRenderPassDescriptor *rp=[MTLRenderPassDescriptor renderPassDescriptor];
            rp.colorAttachments[0].texture=tex;
            rp.colorAttachments[0].loadAction=MTLLoadActionClear;
            rp.colorAttachments[0].clearColor=MTLClearColorMake(0,1,0,1);
            rp.colorAttachments[0].storeAction=MTLStoreActionStore;
            id<MTLRenderCommandEncoder> enc=[cb renderCommandEncoderWithDescriptor:rp];
            if(!enc)return 7;
            [enc endEncoding];
            dispatch_semaphore_t client=dispatch_semaphore_create(0),finished=dispatch_semaphore_create(0);
            __block uint64_t start=0,end=0;
            __block long timeout=-1;
            [cb addCompletedHandler:^(id<MTLCommandBuffer> done){
                start=now();
                timeout=dispatch_semaphore_wait(client,dispatch_time(DISPATCH_TIME_NOW,budget*NSEC_PER_MSEC));
                end=now();
                dispatch_semaphore_signal(finished);
            }];
            if(kind==3)dispatch_semaphore_signal(client);
            uint64_t t0=now();
            [cb commit];
            uint64_t t1=now();
            if(mode==1)[cb waitUntilScheduled];
            uint64_t t2=now();
            if(kind!=3) dispatch_semaphore_signal(client);
            if(dispatch_semaphore_wait(finished,dispatch_time(DISPATCH_TIME_NOW,2*NSEC_PER_SEC)))return 8;
            [cb waitUntilCompleted];
            counters(&c1,NULL,&s1,NULL,NULL,NULL,NULL,NULL);rb(&r1,NULL);
            printf("mode=%d budget=%d timeout=%d callback_ended_before_release=%d commit_ms=%.3f scheduled_ms=%.3f callback_ms=%.3f rb=%llu cg=%llu upgrade=%llu status=%lu\n",mode,budget,timeout!=0,end<=t2,(t1-t0)/1e6,(t2-t1)/1e6,(end-start)/1e6,r1-r0,c1-c0,s1-s0,(unsigned long)cb.status);
            if(cb.status!=MTLCommandBufferStatusCompleted)return 9;
        }
    }
    CFRelease(surf);
    return 0;
}}
