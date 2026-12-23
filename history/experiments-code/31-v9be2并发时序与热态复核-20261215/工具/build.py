"""Build a local candidate. Source copies and outputs stay in this incremental directory."""
from live import *
import shutil,difflib
previous=next(root.parent.glob('30-v9be2等待通知*'))
base=previous/'候选/metal-v422'
lib='libv9mtlinitfix.dylib'
check(sha(base/lib)=='d44090133e7964d0bc971ab3ecc8bd0a2024a74e74360681f86aa0be0a404c67','source library')
for row in (previous/'SHA256SUMS.txt').read_text().splitlines():
 h,p=row.split('  ',1)
 check(sha(previous/p)==h,p)
system=Path('/Library/GPUBundles/V9AV1')/lib
check(sha(system)=='cb9234403711f18bd500b5bc197cce92537b56bea094332b8586f7bf3131ed88','active version')
dst=root/'候选/metal-v423'
dst.mkdir(parents=True)
shutil.copytree(base/'source',dst/'source')
q=dst/'source/queue-candidate.m'
old=q.read_text()
sp.run(['/usr/bin/patch','-p1','-i',str(previous/'候选/profile-timer.diff')],cwd=dst,check=True)
s=q.read_text()
check(s.replace('__attribute__((constructor))','')==(previous/'工具/profile-timer/queue-candidate.m').read_text(),'timer equivalence')
def sub(a,b):
 global s
 check(s.count(a)==1,a)
 s=s.replace(a,b)
sub('v4.22 wait notification candidate','v4.23 bounded pacing completion candidate')
sub('#define V9MTL_VERSION_STR "v4.22"','#define V9MTL_VERSION_STR "v4.23"')
sub('V9MTL_V422_FORCE','V9MTL_V423_FORCE')
sub('    uint8_t  explicitly_enqueued;', '    uint8_t  explicitly_enqueued, pace_observer;')
sub('uint8_t engine_mask, eligible, dependency_hazard, enqueue_pending;','uint8_t engine_mask, eligible, dependency_hazard, enqueue_pending, pace_finished;')
sub('static void record_render_pass_info(id cb, id desc) {','''// Only affects optional pacing. The ticket remains visible to the original
// cross-engine dependency checks until the original completion handler runs.
static uint64_t g_recent_pace_wait_ns; // g_eng_lock
static bool request_pace_observer_locked(CbTrackSlot *s) {
    if (!g_recent_pace_wait_ns || s->pace_observer || s->has_ev_wait ||
        s->explicitly_enqueued || (s->engine_mask & ~(1u << ENGINE_RCS))) return false;
    const uint64_t now = uptime_ns();
    if (now < g_recent_pace_wait_ns || now - g_recent_pace_wait_ns > MQ_SHALLOW_WINDOW_NS) return false;
    s->pace_observer = 1;
    return true;
}
static void pace_render_completed(void *cb) {
    bool changed = false;
    os_unfair_lock_lock(&g_eng_lock);
    for (QueueInflightNode *n=g_q_nodes; n; n=n->next) {
        if (n->cb != cb) continue;
        if (n->eligible && !n->dependency_hazard && !n->enqueue_pending &&
            !n->pace_finished && n->engine_mask == (1u << ENGINE_RCS)) {
            n->pace_finished = 1;
            changed = true;
        }
        break;
    }
    os_unfair_lock_unlock(&g_eng_lock);
    if (changed) signal_all_pace_stripes_if_any();
}
static void observe_render_completion(id cb) {
    // The block holds no strong reference to cb. The callback argument is
    // still alive, so a recycled pointer cannot refer to a different object.
    void (^observer)(id<MTLCommandBuffer>)=^(id<MTLCommandBuffer> done) {
        if (done.status == MTLCommandBufferStatusCompleted)
            pace_render_completed((void *)done);
    };
    ((void(*)(id, SEL, void(^)(id<MTLCommandBuffer>)))objc_msgSend)(cb, g_sel_addCompletedHandler, observer);
}
static void record_render_pass_info(id cb, id desc) {''')
sub('    if (!hasWrite) { hasWrite=true; tmp.has_private_write=1; }','''    bool observe = false;
    if (!hasWrite) { hasWrite=true; tmp.has_private_write=1; }''')
sub('''        s->engine = ENGINE_RCS;
        s->engine_mask |= (1u<<ENGINE_RCS);''','''        s->engine = ENGINE_RCS;
        s->engine_mask |= (1u<<ENGINE_RCS);
        observe = g_sel_addCompletedHandler && request_pace_observer_locked(s);''')
sub('''        release_managed_array(tmp.managed_writes, tmp.managed_count);
    }
}''','''        release_managed_array(tmp.managed_writes, tmp.managed_count);
    }
    if (observe) observe_render_completion(cb);
}''')
sub('''        total_q++;
        if (n->q == q) same_q++;''','''        if (n->pace_finished) continue;
        total_q++;
        if (n->q == q) same_q++;''')
sub('''        if (!wait_more || now >= deadline) {
            QueuePaceProfile *prof''','''        if (wait_more && !counted) g_recent_pace_wait_ns = now;
        if (!wait_more || now >= deadline) {
            QueuePaceProfile *prof''')
for start,stop in [('static bool queue_conflict_locked(', 'static bool get_cb_snapshot('),('static void hook_cb_commit(', '// QuartzCore can suppress'),('static uint64_t reserve_q_inflight(', 'static void clear_inflight_identity(')]:
 check(old[old.index(start):old.index(stop,old.index(start))] in s,'preserve '+start)
q.write_text(s)
(dst/'v422-v423.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),fromfile='a/source/queue-candidate.m',tofile='b/source/queue-candidate.m')))
reg=(base/'regression.py').read_text().replace('V422','V423').replace('v422','v423').replace('4.22','4.23')
(dst/'regression.py').write_text(reg)
sp.run(['/usr/bin/clang','-O2','-dynamiclib','-fblocks','-fno-objc-arc','-framework','Foundation','-framework','IOSurface','-framework','Metal','-framework','CoreFoundation','-install_name','/Library/GPUBundles/V9AV1/'+lib,q,'-o',dst/lib],check=True)
for args in [['-s','-','--force'],['--verify','--strict']]:sp.run(['/usr/bin/codesign',*args,dst/lib],check=True)
def exports(p):return sorted(sp.check_output(['/usr/bin/nm','-gjU',p],text=True).splitlines())
check(exports(dst/lib)==exports(system),'exports')
print('exports',len(exports(dst/lib)),'installed',sha(system),'candidate',sha(dst/lib))
