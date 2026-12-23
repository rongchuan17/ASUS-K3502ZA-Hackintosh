/* K3502ZA Depth compatibility, embedded in v9mtlinitfix 4.4.
 * Exact TGL donor and libxedrv UUIDs guard all private-layout hooks.
 * Clear the Hi-Z offset before resource creation; retain pitch and writable flags.
 * Device-created depth textures use an isolated tracked heap. Existing application
 * heaps retain their allocation policy. Mixed depth+stencil clears are separated
 * on the same command buffer, preserving application depth load/store semantics.
 * No kernel resolve, MMIO writes, CPU waits, or executable-code patches.
 */
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#import <os/lock.h>
#include <dlfcn.h>
#import <objc/message.h>
#include <mach-o/loader.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>
static os_unfair_lock g_depth_lock=OS_UNFAIR_LOCK_INIT;
static int g_depth_installed=0,g_depth_guard_failed=0;
static ptrdiff_t g_info_off=-1;
static Class g_cls_igaccel_tex=Nil;
static SEL g_sel_depth_gpuAddress=NULL;
static SEL g_sel_depth_renderEnc=NULL;
static uint64_t g_layouts=0,g_states=0;
typedef id(*InitTex)(id,SEL,id,id,uint64_t,uint64_t,uint64_t,uint64_t,void*,uint32_t);
typedef id(*InitHeap)(id,SEL,id,id,uint64_t,uint64_t,id,id,void*,uint32_t);
typedef void(*InitState)(id,SEL,id);
typedef id(*InitQueue)(id,SEL,id,id);
typedef id(*InitDevice)(id,SEL,uint32_t);static InitDevice g_init_dev;
typedef id(*NewTex)(id,SEL,id);
static NewTex g_new_tex,g_render,g_parallel;static uint64_t g_routed,g_split,g_fallback;
static InitTex g_init_tex=NULL;static InitHeap g_init_heap=NULL;static InitState g_init_state=NULL;static InitQueue g_init_queue=NULL;
static bool disabled(void) {
#ifdef V9DEPTH_FAST_DISABLED
    return V9DEPTH_FAST_DISABLED();
#else
#ifdef V9DEPTH_PARENT_DISABLED
    if(V9DEPTH_PARENT_DISABLED())return true;
#endif
    return getenv("V9DEPTH_DISABLE") || access("/Library/GPUBundles/v9depthfix-disable",F_OK)==0;
#endif
}
static bool depth_format(NSUInteger f) {
    return f==MTLPixelFormatDepth16Unorm || f==MTLPixelFormatDepth32Float ||
           f==MTLPixelFormatDepth24Unorm_Stencil8 || f==MTLPixelFormatDepth32Float_Stencil8;
}
static void patch_layout(id desc,void *args,uint32_t size) {
    if(!desc || !args || size!=0xec0 || !depth_format([(MTLTextureDescriptor *)desc pixelFormat]) || disabled())return;
    uint8_t *p=args;uint32_t zero=0;
    memcpy(p+0xe8c,&zero,4); // Hi-Z offset; copied to m_Info+0x13c BEFORE superclass resource creation
    // Preserve auxiliary pitch and unrelated resource-layout fields.
    __atomic_fetch_add(&g_layouts,1,__ATOMIC_RELAXED);
}
static id init_tex(id self,SEL cmd,id dev,id desc,uint64_t sys,uint64_t row,uint64_t vid,uint64_t vrow,void *args,uint32_t size) {
    patch_layout(desc,args,size);
    InitTex fn=__atomic_load_n(&g_init_tex,__ATOMIC_ACQUIRE);
    return fn(self,cmd,dev,desc,sys,row,vid,vrow,args,size);
}
static id init_heap(id self,SEL cmd,id heap,id resource,uint64_t offset,uint64_t length,id dev,id desc,void *args,uint32_t size) {
    patch_layout(desc,args,size);
    InitHeap fn=__atomic_load_n(&g_init_heap,__ATOMIC_ACQUIRE);
    return fn(self,cmd,heap,resource,offset,length,dev,desc,args,size);
}
static void init_state(id self,SEL cmd,id dev) {
    InitState fn=__atomic_load_n(&g_init_state,__ATOMIC_ACQUIRE);
    if(g_info_off>=0 && depth_format([(id<MTLTexture>)self pixelFormat]) && !disabled()) {
        uint8_t *p=(uint8_t *)(void *)self+g_info_off;
        uint32_t zero=0;uint16_t flags=0;memcpy(&flags,p+0x1ac,2);
        memcpy(p+0x13c,&zero,4);flags&=(uint16_t)~0x140u;memcpy(p+0x1ac,&flags,2);
        __atomic_fetch_add(&g_states,1,__ATOMIC_RELAXED);
    }
    fn(self,cmd,dev);
}
// An allocation descriptor cannot tell us if a texture will ever be the
// destination of a resolve. Keep this compatibility path process opt-in.
// Only device-owned private 2D color surfaces qualify. Caller heaps, views,
// untracked resources and shader-write allocations retain their own policy.
static bool v9_resolve_heap_enabled(void) {
    static dispatch_once_t once;
    static bool enabled;
    dispatch_once(&once, ^{
        const char *v=getenv("V9MTL_RESOLVE_HEAP");
        enabled=v && !strcmp(v,"1");
    });
    return enabled;
}
// Exact-size reuse only. Each heap is still tracked and dedicated to one
// texture at a time. The cache never retains textures or chooses an offset.
#define V9_CACHE_SLOTS 128u
#define V9_CACHE_BYTES (18u*1024u*1024u)
#define V9_IDLE_NS (2ull*NSEC_PER_SEC)
typedef struct {
    id<MTLHeap> heap;
    id<MTLDevice> device; // non-owning, device retained by heap
    NSUInteger size,align;
} V9HeapSlot;
static V9HeapSlot v9_slots[V9_CACHE_SLOTS];
static os_unfair_lock v9_heap_lock=OS_UNFAIR_LOCK_INIT;
static NSUInteger v9_bytes;
static unsigned v9_next,v9_probe;
static uint64_t v9_last_use;
static bool v9_scheduled;

static void v9_expire(void *unused) {
    (void)unused;
    id<MTLHeap> stale[V9_CACHE_SLOTS];
    unsigned count=0;
    os_unfair_lock_lock(&v9_heap_lock);
    uint64_t elapsed=clock_gettime_nsec_np(CLOCK_UPTIME_RAW)-v9_last_use;
    if(elapsed>=V9_IDLE_NS){
        for(unsigned i=0;i<V9_CACHE_SLOTS;i++){
            if(v9_slots[i].heap)stale[count++]=v9_slots[i].heap;
        }
        memset(v9_slots,0,sizeof(v9_slots));
        v9_bytes=v9_next=v9_probe=0;
        v9_scheduled=false;
    }
    os_unfair_lock_unlock(&v9_heap_lock);
    for(unsigned i=0;i<count;i++)[stale[i] release];
    if(elapsed<V9_IDLE_NS)
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(V9_IDLE_NS-elapsed)),
                         dispatch_get_global_queue(QOS_CLASS_UTILITY,0),NULL,v9_expire);
}
static void v9_remember(id<MTLHeap> heap,id<MTLDevice> dev,MTLSizeAndAlign sa) {
    id<MTLHeap> stale[V9_CACHE_SLOTS];
    unsigned count=0;
    [heap retain];
    os_unfair_lock_lock(&v9_heap_lock);
    // Drop the oldest entries on saturation. A live texture owns its heap.
    for(unsigned n=0;n<V9_CACHE_SLOTS;n++){
        V9HeapSlot *e=&v9_slots[v9_next];
        if(e->heap){
            stale[count++]=e->heap;
            v9_bytes-=e->size;
            *e=(V9HeapSlot){0};
        }
        if(v9_bytes+sa.size<=V9_CACHE_BYTES)break;
        v9_next=(v9_next+1)%V9_CACHE_SLOTS;
    }
    v9_slots[v9_next]=(V9HeapSlot){heap,dev,sa.size,sa.align};
    v9_bytes+=sa.size;
    v9_probe=v9_next=(v9_next+1)%V9_CACHE_SLOTS;
    v9_last_use=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
    bool start=!v9_scheduled;
    v9_scheduled=true;
    os_unfair_lock_unlock(&v9_heap_lock);
    for(unsigned i=0;i<count;i++)[stale[i] release];
    if(start)dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,(int64_t)V9_IDLE_NS),
                              dispatch_get_global_queue(QOS_CLASS_UTILITY,0),NULL,v9_expire);
}
static id v9_try_reuse(id<MTLDevice> dev,MTLTextureDescriptor *td,MTLSizeAndAlign sa) {
    id<MTLHeap> heap=nil;
    uint64_t now_ns = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
    uint64_t prev_use = 0;
    os_unfair_lock_lock(&v9_heap_lock);
    for(unsigned n=0;n<V9_CACHE_SLOTS;n++){
        unsigned i=(v9_probe+n)%V9_CACHE_SLOTS;
        V9HeapSlot *e=&v9_slots[i];
        if(e->device==dev && e->size==sa.size && e->align==sa.align && e->heap){
            prev_use = v9_last_use;
            // P1-U8: require >=32ms idle cooldown before reusing zero-usedSize heap.
            if (prev_use != 0 && now_ns >= prev_use && (now_ns - prev_use) < 32000000ULL) break;
            heap=[e->heap retain];
            v9_probe=(i+1)%V9_CACHE_SLOTS;
            v9_last_use=now_ns;
            break;
        }
    }
    os_unfair_lock_unlock(&v9_heap_lock);
    if(!heap)return nil;
    @try {
        if(!heap.usedSize && [heap maxAvailableSizeWithAlignment:sa.align]>=sa.size)
            return [heap newTextureWithDescriptor:td];
        return nil;
    } @finally { [heap release]; }
}
static id v9_color_target(id<MTLDevice> dev,MTLTextureDescriptor *td) {
    if(!v9_resolve_heap_enabled() || !td) return nil;
    MTLPixelFormat fmt=td.pixelFormat;
    if((fmt!=MTLPixelFormatRGBA8Unorm && fmt!=MTLPixelFormatBGRA8Unorm) ||
       td.storageMode!=MTLStorageModePrivate || td.textureType!=MTLTextureType2D ||
       td.sampleCount!=1 || td.mipmapLevelCount!=1 || td.arrayLength!=1 || td.depth!=1 ||
       !td.width || !td.height || td.hazardTrackingMode==MTLHazardTrackingModeUntracked ||
       td.cpuCacheMode!=MTLCPUCacheModeDefaultCache || !td.allowGPUOptimizedContents ||
       (td.usage!=MTLTextureUsageRenderTarget &&
        td.usage!=(MTLTextureUsageRenderTarget|MTLTextureUsageShaderRead)) ||
       !__atomic_load_n(&g_depth_installed,__ATOMIC_ACQUIRE) || disabled()) return nil;
    MTLSizeAndAlign sa=[dev heapTextureSizeAndAlignWithDescriptor:td];
    if(!sa.size || !sa.align) return nil;
    bool cacheable=sa.size<=512*1024;
    if(cacheable){
        id reused=v9_try_reuse(dev,td,sa);
        if(reused)return reused;
    }
    MTLHeapDescriptor *hd=[MTLHeapDescriptor new];
    hd.storageMode=MTLStorageModePrivate;
    hd.hazardTrackingMode=MTLHazardTrackingModeTracked;
    hd.size=sa.size;
    id<MTLHeap> heap=nil;
    @try {
        heap=[dev newHeapWithDescriptor:hd];
        id texture=[heap newTextureWithDescriptor:td];
        if(texture && cacheable)v9_remember(heap,dev,sa);
        return texture;
    } @finally {
        [heap release];
        [hd release];
    }
}
static id new_tex(id self,SEL cmd,id desc) {
    MTLTextureDescriptor *td=desc;
    id color=v9_color_target(self,td);
    if(color)return color; // +1 from newTexture. On nil use original allocation.
    if(!td || !depth_format(td.pixelFormat) || td.storageMode!=MTLStorageModePrivate || disabled())return __atomic_load_n(&g_new_tex,__ATOMIC_ACQUIRE)(self,cmd,desc);
    MTLSizeAndAlign sa=[(id<MTLDevice>)self heapTextureSizeAndAlignWithDescriptor:td];
    if(!sa.size || sa.size>UINT64_MAX-0xffff)return __atomic_load_n(&g_new_tex,__ATOMIC_ACQUIRE)(self,cmd,desc);
    MTLHeapDescriptor *hd=[MTLHeapDescriptor new];hd.storageMode=td.storageMode;hd.cpuCacheMode=td.cpuCacheMode;
    hd.hazardTrackingMode=td.hazardTrackingMode==MTLHazardTrackingModeUntracked?MTLHazardTrackingModeUntracked:MTLHazardTrackingModeTracked;
    hd.size=(sa.size+0xffff)&~(NSUInteger)0xffff;
    id<MTLHeap> heap=[(id<MTLDevice>)self newHeapWithDescriptor:hd];[hd release];
    id result=heap?[heap newTextureWithDescriptor:td]:nil;[heap release];
    if(result){SEL gaSel=g_sel_depth_gpuAddress?g_sel_depth_gpuAddress:sel_registerName("gpuAddress");uint64_t ga=((uint64_t(*)(id,SEL))objc_msgSend)(result,gaSel);if(!ga || (ga&0xffff)){[result release];result=nil;}}
    if(result){__atomic_fetch_add(&g_routed,1,__ATOMIC_RELAXED);return result;}
    __atomic_fetch_add(&g_fallback,1,__ATOMIC_RELAXED);return nil; // Allocation failure is preferable to silently returning an invalid-depth resource.
}
static id prepare_render(id cb,MTLRenderPassDescriptor *rp) {
    if(__builtin_expect(!__atomic_load_n(&g_depth_installed,__ATOMIC_ACQUIRE) || !rp, 0))return rp;
    MTLRenderPassDepthAttachmentDescriptor *da=rp.depthAttachment;
    id<MTLTexture> z=da?da.texture:nil;
    if(__builtin_expect(!z, 1))return rp;
    MTLRenderPassStencilAttachmentDescriptor *sa=rp.stencilAttachment;
    if(__builtin_expect(!sa || sa.loadAction!=MTLLoadActionClear || !sa.texture || disabled(), 1))return rp;
    Class texCls=g_cls_igaccel_tex;
    if(!texCls || (object_getClass(z)!=texCls && ![z isKindOfClass:texCls]) || !depth_format(z.pixelFormat))return rp;
    uint8_t *info=(uint8_t*)(void*)z+g_info_off;uint32_t hiz;memcpy(&hiz,info+0x13c,4);if(hiz)return rp;
    MTLRenderPassDescriptor *pre=[rp copy];
    MTLRenderPassColorAttachmentDescriptorArray *catts=pre.colorAttachments;
    for(NSUInteger i=0;i<8;i++){MTLRenderPassColorAttachmentDescriptor *ca=catts[i];ca.texture=nil;ca.resolveTexture=nil;}
    MTLRenderPassDepthAttachmentDescriptor *pda=pre.depthAttachment;pda.texture=nil;pda.resolveTexture=nil;
    MTLRenderPassStencilAttachmentDescriptor *psa=pre.stencilAttachment;psa.storeAction=MTLStoreActionStore;psa.storeActionOptions=MTLStoreActionOptionNone;psa.resolveTexture=nil;
    pre.visibilityResultBuffer=nil;
    MTLRenderPassSampleBufferAttachmentDescriptorArray *satts=pre.sampleBufferAttachments;
    for(NSUInteger i=0;i<4;i++)satts[i].sampleBuffer=nil;
    id<MTLRenderCommandEncoder> enc = nil;
#ifdef V9DEPTH_ENTER_PREINIT
    V9DEPTH_ENTER_PREINIT();
#endif
    @try {
        SEL rsel=g_sel_depth_renderEnc?g_sel_depth_renderEnc:sel_registerName("renderCommandEncoderWithDescriptor:");
        enc=__atomic_load_n(&g_render,__ATOMIC_ACQUIRE)(cb,rsel,pre);
        if (enc) [enc endEncoding];
    } @finally {
#ifdef V9DEPTH_EXIT_PREINIT
        V9DEPTH_EXIT_PREINIT();
#endif
        [pre release];
    }
    if(!enc)return rp;
    MTLRenderPassDescriptor *main=[[rp copy] autorelease];main.stencilAttachment.loadAction=MTLLoadActionLoad;
    __atomic_fetch_add(&g_split,1,__ATOMIC_RELAXED);return main;
}
static id render(id self,SEL cmd,id rp){return __atomic_load_n(&g_render,__ATOMIC_ACQUIRE)(self,cmd,prepare_render(self,rp));}
static id parallel(id self,SEL cmd,id rp){return __atomic_load_n(&g_parallel,__ATOMIC_ACQUIRE)(self,cmd,prepare_render(self,rp));}
static void override_method(Class c,Method m,SEL sel,IMP replacement,NewTex *orig){__atomic_store_n(orig,(NewTex)method_getImplementation(m),__ATOMIC_RELEASE);if(!class_addMethod(c,sel,replacement,method_getTypeEncoding(m)))method_setImplementation(m,replacement);}
static bool image_uuid(const void *base,const uint8_t want[16]) {

    if(!base)return false;const struct mach_header_64 *h=base;if(h->magic!=MH_MAGIC_64 || h->ncmds>128)return false;
    const uint8_t *p=(const uint8_t *)(h+1),*end=p+h->sizeofcmds;
    for(uint32_t i=0;i<h->ncmds;i++) {
        if(p+sizeof(struct load_command)>end)return false;
        const struct load_command *c=(const void *)p;if(c->cmdsize<8 || p+c->cmdsize>end)return false;
        if(c->cmd==LC_UUID && c->cmdsize>=sizeof(struct uuid_command))return memcmp(((const struct uuid_command *)c)->uuid,want,16)==0;
        p+=c->cmdsize;
    }return false;
}
static bool adapter_is_compatible(Method nt) {
    if(!nt)return false;
    Dl_info adapter={0};
    if(!dladdr((void*)method_getImplementation(nt),&adapter) || !adapter.dli_fbase)return false;
    static const uint8_t kTglUuid[16]={0x2b,0x84,0x9e,0x57,0xac,0x6a,0x32,0x16,0xa6,0x7b,0x38,0xe0,0x80,0x60,0x35,0x85};
    if(image_uuid(adapter.dli_fbase,kTglUuid))return true;
    if(!adapter.dli_fname || !adapter.dli_fname[0])return false;
    void *h=dlopen(adapter.dli_fname,RTLD_NOLOAD|RTLD_LAZY);
    if(!h)return false;
    typedef uint32_t (*AbiFn)(void);
    AbiFn abi=(AbiFn)dlsym(h,"xedrv_depth_compat_abi_version");
    Dl_info sym={0};
    bool ok=(abi && dladdr((void*)abi,&sym) && sym.dli_fbase==adapter.dli_fbase && abi()==1u);
    dlclose(h);
    return ok;
}
static bool guarded(Method m,uintptr_t offset,const void **base) {
    if(!m)return false;Dl_info d={0};IMP imp=method_getImplementation(m);
    if(!dladdr((const void *)imp,&d) || !d.dli_fbase || (uintptr_t)imp-(uintptr_t)d.dli_fbase!=offset || !image_uuid(d.dli_fbase,(const uint8_t[]){0x2b,0x84,0x9e,0x57,0xac,0x6a,0x32,0x16,0xa6,0x7b,0x38,0xe0,0x80,0x60,0x35,0x85}))return false;
    if(*base && *base!=d.dli_fbase)return false;*base=d.dli_fbase;return true;
}
__attribute__((visibility("default"))) void v9depthfix_ensure_installed(void);
static id init_device(id self,SEL cmd,uint32_t port){id r=__atomic_load_n(&g_init_dev,__ATOMIC_ACQUIRE)(self,cmd,port);v9depthfix_ensure_installed();return r;}
static id init_queue(id self,SEL cmd,id dev,id desc) {v9depthfix_ensure_installed();return __atomic_load_n(&g_init_queue,__ATOMIC_ACQUIRE)(self,cmd,dev,desc);}
__attribute__((visibility("default"))) void v9depthfix_ensure_installed(void) {
    if(disabled() || __atomic_load_n(&g_depth_installed,__ATOMIC_ACQUIRE) || __atomic_load_n(&g_depth_guard_failed,__ATOMIC_ACQUIRE))return;
    os_unfair_lock_lock(&g_depth_lock);
    if(__atomic_load_n(&g_depth_installed,__ATOMIC_ACQUIRE) || __atomic_load_n(&g_depth_guard_failed,__ATOMIC_ACQUIRE)){os_unfair_lock_unlock(&g_depth_lock);return;}
    Class c=objc_getClass("MTLIGAccelTexture");
    if(!c) {
        Class dc=objc_getClass("MTLIOAccelDevice");Method dm=dc?class_getInstanceMethod(dc,sel_registerName("initWithAcceleratorPort:")):NULL;
        if(dm && !__atomic_load_n(&g_init_dev,__ATOMIC_ACQUIRE)){__atomic_store_n(&g_init_dev,(InitDevice)method_getImplementation(dm),__ATOMIC_RELEASE);method_setImplementation(dm,(IMP)init_device);}
        Class q=objc_getClass("MTLIOAccelCommandQueue");Method m=q?class_getInstanceMethod(q,sel_registerName("initWithDevice:descriptor:")):NULL;
        if(m && !__atomic_load_n(&g_init_queue,__ATOMIC_ACQUIRE)){__atomic_store_n(&g_init_queue,(InitQueue)method_getImplementation(m),__ATOMIC_RELEASE);method_setImplementation(m,(IMP)init_queue);}
        os_unfair_lock_unlock(&g_depth_lock);return;
    }
    Method t=class_getInstanceMethod(c,sel_registerName("initWithDevice:descriptor:sysMemSize:sysMemRowBytes:vidMemSize:vidMemRowBytes:args:argsSize:"));
    Method h=class_getInstanceMethod(c,sel_registerName("initWithHeap:resource:offset:length:device:descriptor:args:argsSize:"));
    Method s=class_getInstanceMethod(c,sel_registerName("initializeHWSurfaceState:"));
    Class dc=objc_getClass("MTLIGAccelDevice"),bc=objc_getClass("MTLIGAccelCommandBuffer");
    SEL ns=sel_registerName("newTextureWithDescriptor:"),rs=sel_registerName("renderCommandEncoderWithDescriptor:"),ps=sel_registerName("parallelRenderCommandEncoderWithDescriptor:");
    Method nt=class_getInstanceMethod(dc,ns),rm=class_getInstanceMethod(bc,rs),pm=class_getInstanceMethod(bc,ps);
    bool adapterOK=adapter_is_compatible(nt);
    Ivar iv=class_getInstanceVariable(c,"m_Info");const void *base=NULL;
    if(!adapterOK || !nt || !rm || !pm || method_getNumberOfArguments(nt)!=3 || method_getNumberOfArguments(rm)!=3 || method_getNumberOfArguments(pm)!=3 || !iv || !guarded(t,0x185bd,&base) || !guarded(h,0x1d3c2,&base) || !guarded(s,0x1ad46,&base) ||
       method_getNumberOfArguments(t)!=10 || method_getNumberOfArguments(h)!=10 || method_getNumberOfArguments(s)!=3 ||
       ivar_getOffset(iv)<0 || (size_t)ivar_getOffset(iv)+0x1b0>class_getInstanceSize(c)) {
        __atomic_store_n(&g_depth_guard_failed,1,__ATOMIC_RELEASE);os_unfair_lock_unlock(&g_depth_lock);return;
    }
    g_info_off=ivar_getOffset(iv);
    g_cls_igaccel_tex=c;
    g_sel_depth_gpuAddress=sel_registerName("gpuAddress");
    g_sel_depth_renderEnc=rs;
    override_method(dc,nt,ns,(IMP)new_tex,&g_new_tex);
    override_method(bc,rm,rs,(IMP)render,&g_render);
    override_method(bc,pm,ps,(IMP)parallel,&g_parallel);
    __atomic_store_n(&g_init_tex,(InitTex)method_getImplementation(t),__ATOMIC_RELEASE);method_setImplementation(t,(IMP)init_tex);
    __atomic_store_n(&g_init_heap,(InitHeap)method_getImplementation(h),__ATOMIC_RELEASE);method_setImplementation(h,(IMP)init_heap);
    __atomic_store_n(&g_init_state,(InitState)method_getImplementation(s),__ATOMIC_RELEASE);method_setImplementation(s,(IMP)init_state);
    __atomic_store_n(&g_depth_installed,1,__ATOMIC_RELEASE);os_unfair_lock_unlock(&g_depth_lock);
}
__attribute__((visibility("default"))) void v9depthfix_get_stats(uint64_t *layouts,uint64_t *states,int *installed,int *guard_failed) {
    if(layouts)*layouts=__atomic_load_n(&g_layouts,__ATOMIC_RELAXED);if(states)*states=__atomic_load_n(&g_states,__ATOMIC_RELAXED);
    if(installed)*installed=__atomic_load_n(&g_depth_installed,__ATOMIC_ACQUIRE);if(guard_failed)*guard_failed=__atomic_load_n(&g_depth_guard_failed,__ATOMIC_ACQUIRE);
}
__attribute__((constructor)) static void ctor(void) {v9depthfix_ensure_installed();}

__attribute__((visibility("default"))) void v9depthfix_extra_stats(uint64_t*routed,uint64_t*split){if(routed)*routed=__atomic_load_n(&g_routed,__ATOMIC_RELAXED);if(split)*split=__atomic_load_n(&g_split,__ATOMIC_RELAXED);}

__attribute__((visibility("default"))) uint64_t v9depthfix_fallback_count(void){return __atomic_load_n(&g_fallback,__ATOMIC_RELAXED);}
