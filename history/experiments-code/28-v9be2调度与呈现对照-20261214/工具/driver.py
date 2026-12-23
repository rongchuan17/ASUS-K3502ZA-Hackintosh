"""Build a private v4.20 variant from the installed v4.17 source set."""
from base import *
import difflib,shutil
orig=next((tool.parents[1]/'07-增量诊断').glob('20261214-v9bb-审计19*/userland-v9mtlinitfix-v417'))
dst=tool.parent/'候选/metal-v420'
lib='libv9mtlinitfix.dylib'
check(sha(orig/lib)==sha(Path('/Library/GPUBundles/V9AV1')/lib)=='cb9234403711f18bd500b5bc197cce92537b56bea094332b8586f7bf3131ed88','version')
dst.mkdir(parents=True)
shutil.copytree(orig/'source',dst/'source')
q=dst/'source/queue-candidate.m';old=s=q.read_text()
def sub(a,b):
 global s
 check(s.count(a)==1,a)
 s=s.replace(a,b)
sub('v4.17 candidate','v4.20 concurrent submission candidate')
sub('#define V9MTL_VERSION_STR "v4.17"','#define V9MTL_VERSION_STR "v4.20"')
sub('getenv("V9MTL_V417_FORCE") != NULL','getenv("V9MTL_V417_FORCE") != NULL || getenv("V9MTL_V420_FORCE") != NULL')
i=s.index('static pthread_mutex_t   g_split_mtx')
k=s.index('typedef struct {',i)
s=s[:i]+s[k:]
i=s.index('static PaceStripe g_pace_stripes')
k=s.index('};',i)+2
s=s[:k]+'''
// Split waits and optional pacing use disjoint locks. A hash collision
// permits an extra wake only; queue identity is checked under g_eng_lock.
'''+s[i:k].replace('g_pace_stripes','g_split_stripes')+s[k:]
i=s.index('static inline void signal_split_waiters_if_any(')
k=s.index('static inline void release_managed_array',i)
s=s[:i]+'''static inline void notify_split(void *q) {
    // Null is the conservative fallback for ambiguous teardown.
    const uint32_t first = q ? pace_stripe_idx(q) : 0;
    const uint32_t end = q ? first + 1 : MQ_PACE_STRIPES;
    __atomic_thread_fence(__ATOMIC_SEQ_CST);
    for (uint32_t i = first; i < end; ++i) {
        PaceStripe *st = &g_split_stripes[i];
        if (__builtin_expect(__atomic_load_n(&st->waiters, __ATOMIC_SEQ_CST) > 0, 0)) {
            pthread_mutex_lock(&st->mtx);
            pthread_cond_broadcast(&st->cv);
            pthread_mutex_unlock(&st->mtx);
        }
    }
}

'''+s[k:]
check(s.count('signal_split_waiters_if_any();')==5,'notify sites')
for arg in ['q','q','completed_q','multi_q ? NULL : single_q','NULL']:
 s=s.replace('signal_split_waiters_if_any();','notify_split('+arg+');',1)
sub('    uint64_t deadline=uptime_ns()+SPLIT_WAIT_TIMEOUT_NS;', '''    PaceStripe *st = &g_split_stripes[pace_stripe_idx(q)];
    uint64_t deadline=uptime_ns()+SPLIT_WAIT_TIMEOUT_NS;''')
s=s.replace('&g_split_mtx','&st->mtx').replace('&g_split_cv','&st->cv').replace('&g_split_waiters','&st->waiters')
sub('''        bool hazard=queue_has_dependency_hazard_locked(q,NULL);
        os_unfair_lock_unlock(&g_eng_lock);
        if(ticket && !hazard)wait_queue_inflight(q,mask,snap.is_signal_only,ticket);
        else __atomic_fetch_add(&g_stat_dependency_skips,1ull,__ATOMIC_RELAXED);''','''        bool hazard=queue_has_dependency_hazard_locked(q,NULL);
        // Ticket order and engine masks cannot change after reservation.
        // New submissions cannot create an older ticket. If a real conflict
        // exists, register the waiter and recheck under the original lock.
        bool conflict=ticket && !hazard && queue_conflict_locked(q,mask,snap.is_signal_only,ticket);
        os_unfair_lock_unlock(&g_eng_lock);
        if(conflict)wait_queue_inflight(q,mask,snap.is_signal_only,ticket);
        else if (!ticket || hazard) __atomic_fetch_add(&g_stat_dependency_skips,1ull,__ATOMIC_RELAXED);''')
q.write_text(s)
(dst/'v417-v420.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),fromfile='v417/source/queue-candidate.m',tofile='v420/source/queue-candidate.m')))
reg=(o/'候选/metal-v419/regression.py').read_text().replace('V419','V420').replace('v419','v420').replace('4.19','4.20')
(dst/'regression.py').write_text(reg)
sp.run(['/usr/bin/clang','-O2','-dynamiclib','-fblocks','-fno-objc-arc','-framework','Foundation','-framework','IOSurface','-framework','Metal','-framework','CoreFoundation','-install_name','/Library/GPUBundles/V9AV1/'+lib,q,'-o',dst/lib],check=True)
for args in [['-s','-','--force'],['--verify','--strict']]:sp.run(['/usr/bin/codesign',*args,dst/lib],check=True)
def exports(p):return sorted(sp.check_output(['/usr/bin/nm','-gjU',p],text=True).splitlines())
check(exports(dst/lib)==exports(orig/lib),'exports')
print('exports',len(exports(dst/lib)),'old',sha(orig/lib),'candidate',sha(dst/lib))
