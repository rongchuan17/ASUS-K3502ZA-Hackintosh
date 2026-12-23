"""Small independent branch of 4.17 for RCS pacing and wakeups. No global installation."""
from live import *
import shutil,difflib
orig=next((root.parent/'07-增量诊断').glob('20261214-v9bb-审计19*/userland-v9mtlinitfix-v417'))
dst=root/'候选/metal-v421'
lib='libv9mtlinitfix.dylib'
check(sha(orig/lib)==sha(Path('/Library/GPUBundles/V9AV1')/lib)=='cb9234403711f18bd500b5bc197cce92537b56bea094332b8586f7bf3131ed88','version')
dst.mkdir(parents=True)
shutil.copytree(orig/'source',dst/'source')
q=dst/'source/queue-candidate.m';old=s=q.read_text()
def sub(a,b):
 global s
 check(s.count(a)==1,a)
 s=s.replace(a,b)
sub('v4.17 candidate','v4.21 RCS concurrency candidate')
sub('#define V9MTL_VERSION_STR "v4.17"','#define V9MTL_VERSION_STR "v4.21"')
sub('getenv("V9MTL_V417_FORCE") != NULL','getenv("V9MTL_V417_FORCE") != NULL || getenv("V9MTL_V421_FORCE") != NULL')
sub('''    if (s) {
        s->q = q;
        if (!s->explicitly_enqueued) s->enqueue_order''','''    const bool invalidate_pace = s && !s->explicitly_enqueued;
    if (s) {
        s->q = q;
        if (!s->explicitly_enqueued) s->enqueue_order''')
sub('''    signal_split_waiters_if_any();
}
static bool queue_conflict_locked''','''    signal_split_waiters_if_any();
    // This transition also invalidates the global optional pacing predicate.
    if (invalidate_pace) signal_all_pace_stripes_if_any();
}
static bool queue_conflict_locked''')
sub('''    if (s) {
        s->has_ev_wait = 1;
        s->seq = ++g_eng_seq;
    }
    os_unfair_lock_unlock(&g_eng_lock);''','''    const bool invalidate_pace = s && !s->has_ev_wait;
    if (s) {
        s->has_ev_wait = 1;
        s->seq = ++g_eng_seq;
    }
    os_unfair_lock_unlock(&g_eng_lock);
    if (invalidate_pace) signal_all_pace_stripes_if_any();''')
sub('''        total_q++;
        if (n->q == q) same_q++;''','''        // A pure compute command on another queue does not consume an RCS
        // slot. Retain all dependency checks above and same-queue accounting.
        if (n->q != q && n->engine_mask == (1u << ENGINE_CCS)) continue;
        total_q++;
        if (n->q == q) same_q++;''')
sub('''    uint32_t remaining = 0;
    os_unfair_lock_lock(&g_eng_lock);''','''    uint32_t remaining = 0;
    void *sole_render_q = NULL;
    bool multiple_render_queues = false;
    os_unfair_lock_lock(&g_eng_lock);''')
sub('''            remaining++;
            p=&(*p)->next;''','''            // Lower bound on the occupancy seen by any pacing waiter.
            // Wake the last render peer even when configurable floors are zero.
            if ((*p)->engine_mask != (1u << ENGINE_CCS)) {
                remaining++;
                if (!sole_render_q) sole_render_q = (*p)->q;
                else if (sole_render_q != (*p)->q) multiple_render_queues = true;
            }
            p=&(*p)->next;''')
sub('if (wake_floor > 0 && remaining < wake_floor) {','if (remaining == 0 || (wake_floor > 0 && remaining < wake_floor)) {')
sub('if (removed_hazard || multi_q || profile_cleared) {','if (removed_nodes > 0 || removed_hazard || multi_q || profile_cleared) {')
sub('''    } else if (completed_q) {
        signal_pace_stripe_if_any(completed_q);
    }
    signal_split_waiters_if_any();''','''    } else {
        if (completed_q) signal_pace_stripe_if_any(completed_q);
        if (!multiple_render_queues && sole_render_q && sole_render_q != completed_q)
            signal_pace_stripe_if_any(sole_render_q);
    }
    signal_split_waiters_if_any();''')
q.write_text(s)
(dst/'v417-v421.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),fromfile='v417/source/queue-candidate.m',tofile='v421/source/queue-candidate.m')))
reg=(o/'候选/metal-v419/regression.py').read_text().replace('V419','V421').replace('v419','v421').replace('4.19','4.21')
(dst/'regression.py').write_text(reg)
sp.run(['/usr/bin/clang','-O2','-dynamiclib','-fblocks','-fno-objc-arc','-framework','Foundation','-framework','IOSurface','-framework','Metal','-framework','CoreFoundation','-install_name','/Library/GPUBundles/V9AV1/'+lib,q,'-o',dst/lib],check=True)
for args in [['-s','-','--force'],['--verify','--strict']]:sp.run(['/usr/bin/codesign',*args,dst/lib],check=True)
def exports(p):return sorted(sp.check_output(['/usr/bin/nm','-gjU',p],text=True).splitlines())
check(exports(dst/lib)==exports(orig/lib),'exports')
print('exports',len(exports(dst/lib)),'old',sha(orig/lib),'candidate',sha(dst/lib))
