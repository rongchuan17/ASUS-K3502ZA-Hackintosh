from pathlib import Path
import difflib
src=next(Path('..').glob('67-*/候选/source/queue-candidate.m')).read_text()
s=src.replace('v4.34','v4.36').replace('V9MTL_V434_FORCE','V9MTL_V436_FORCE')
a=s.index('static id get_or_create_sync_pipeline(id dev)')
b=s.index('    id<MTLComputePipelineState> newPipe',a)
c=s.index('// --- v1 Render HW',b)
check=s[a:b]
body=s[b:c]
s=s[:a]+'''// Published slots are stable for the lifetime of this process. g_lock protects
// group lookup and ownership only. Never compile or wait while holding it.
static dispatch_group_t pipeBusy[MAX_CACHED_DEVICES];
static __thread unsigned pipeDepth;
static id build_sync_pipeline(id dev) {
    void *key=(void *)dev;
    int idx;
'''+body+check+'''
    if (idx<0) return build_sync_pipeline(dev);
    if (pipeDepth) return build_sync_pipeline(dev); // preserve the native path on reentry
    dispatch_group_t local=dispatch_group_create();
    if (!local) return build_sync_pipeline(dev);
    os_unfair_lock_lock(&g_lock);
    id cached=(id)g_devices[idx].syncPipe;
    if (cached || g_devices[idx].syncPipeFailed) {
        os_unfair_lock_unlock(&g_lock);
        dispatch_release(local);
        return cached;
    }
    dispatch_group_t owner=pipeBusy[idx];
    if (owner) {
        dispatch_retain(owner);
        os_unfair_lock_unlock(&g_lock);
        dispatch_release(local);
        // Bound the extra delay if another thread needs the caller's queue.
        dispatch_group_wait(owner,dispatch_time(DISPATCH_TIME_NOW, 25*NSEC_PER_MSEC));
        dispatch_release(owner);
        os_unfair_lock_lock(&g_lock);
        cached=(id)g_devices[idx].syncPipe;
        os_unfair_lock_unlock(&g_lock);
        if (cached) return cached;
        // Preserve an independent attempt after timeout or failed construction.
    } else {
        dispatch_group_enter(local);
        pipeBusy[idx]=local;
        os_unfair_lock_unlock(&g_lock);
    }
    ++pipeDepth;
    @try { return build_sync_pipeline(dev); }
    @finally {
        --pipeDepth;
        if (!owner) {
            os_unfair_lock_lock(&g_lock);
            pipeBusy[idx]=NULL;
            os_unfair_lock_unlock(&g_lock);
            dispatch_group_leave(local);
            dispatch_release(local);
        }
    }
}

'''+s[c:]
Path('候选/source/queue-candidate.m').write_text(s)
Path('证据/changes.diff').write_text(''.join(difflib.unified_diff(src.splitlines(True),s.splitlines(True))))
