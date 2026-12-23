from pathlib import Path
p=Path('候选/source/v9depthfix.m')
s=(next(Path('..').glob('46-*'))/'候选/metal-v431/source/v9depthfix.m').read_text()
a=s.index('static id v9_color_target')
s=s[:a]+'''// Retain no heap between batches. Metal owns lifetime and chooses offsets.
// Hold the lock for weak slot access only, never across a device allocation.
static os_unfair_lock v9_heap_lock=OS_UNFAIR_LOCK_INIT;
static __weak id<MTLHeap> v9_active_heap[3];
static id v9_new_color_heap_texture(id<MTLDevice> dev, MTLTextureDescriptor *td,
                                    NSUInteger size, int slot) {
    MTLHeapDescriptor *hd=[MTLHeapDescriptor new];
    hd.storageMode=MTLStorageModePrivate;
    hd.hazardTrackingMode=MTLHazardTrackingModeTracked;
    hd.size=size;
    id<MTLHeap> heap=nil;
    @try {
        heap=[dev newHeapWithDescriptor:hd];
        id texture=[heap newTextureWithDescriptor:td];
        if(texture && slot>=0) {
            os_unfair_lock_lock(&v9_heap_lock);
            v9_active_heap[slot]=heap;
            os_unfair_lock_unlock(&v9_heap_lock);
        }
        return texture;
    } @finally {
        [heap release];
        [hd release];
    }
}
'''+s[a:]
a=s.index('    MTLHeapDescriptor *hd=',s.index('static id v9_color_target'))
b=s.index('\n}',a)
s=s[:a]+'''    // Four at a time for small targets. Large allocations stay dedicated.
    if(sa.size<=512*1024 && sa.align<=512*1024) {
        int slot=sa.size<=64*1024 ? 0 : sa.size<=192*1024 ? 1 : 2;
        @autoreleasepool {
            os_unfair_lock_lock(&v9_heap_lock);
            id<MTLHeap> heap=v9_active_heap[slot];
            os_unfair_lock_unlock(&v9_heap_lock);
            if(heap && heap.device==dev && [heap maxAvailableSizeWithAlignment:sa.align]>=sa.size) {
                id texture=[heap newTextureWithDescriptor:td];
                if(texture)return texture;
            }
        }
        NSUInteger stride=((sa.size+sa.align-1)/sa.align)*sa.align;
        id texture=v9_new_color_heap_texture(dev,td,4*stride,slot);
        if(texture)return texture;
    }
    return v9_new_color_heap_texture(dev,td,sa.size,-1);'''+s[b:]
p.write_text(s)
