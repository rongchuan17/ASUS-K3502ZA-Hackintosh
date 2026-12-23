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
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,V9_IDLE_NS-elapsed),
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
    if(start)dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,V9_IDLE_NS),
                              dispatch_get_global_queue(QOS_CLASS_UTILITY,0),NULL,v9_expire);
}
static id v9_try_reuse(id<MTLDevice> dev,MTLTextureDescriptor *td,MTLSizeAndAlign sa) {
    id<MTLHeap> heap=nil;
    os_unfair_lock_lock(&v9_heap_lock);
    for(unsigned n=0;n<V9_CACHE_SLOTS;n++){
        unsigned i=(v9_probe+n)%V9_CACHE_SLOTS;
        V9HeapSlot *e=&v9_slots[i];
        if(e->device==dev && e->size==sa.size && e->align==sa.align && e->heap){
            heap=[e->heap retain];
            v9_probe=(i+1)%V9_CACHE_SLOTS;
            v9_last_use=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
            break;
        }
    }
    os_unfair_lock_unlock(&v9_heap_lock);
    if(!heap)return nil;
    // Availability is a hint. Metal's automatic allocator arbitrates races.
    // A failed probe always falls through to a fresh exact-size heap.
    @try {
        if(!heap.usedSize && [heap maxAvailableSizeWithAlignment:sa.align]>=sa.size)
            return [heap newTextureWithDescriptor:td];
        return nil;
    } @finally { [heap release]; }
}
