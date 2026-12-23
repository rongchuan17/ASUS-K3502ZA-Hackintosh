from pathlib import Path
p=Path('候选/source/queue-candidate.m')
s=(next(Path('..').glob('46-*'))/'候选/metal-v431/source/queue-candidate.m').read_text().replace('v4.31','v4.32').replace('V431_FORCE','V432_FORCE')
s=s[:s.index('static pthread_mutex_t   g_split_mtx')]+s[s.index('typedef struct {\n    pthread_mutex_t mtx;'):]
a=s.index('static inline void signal_split_waiters_if_any(void)')
b=s.index('static inline void release_managed_array',a)
s=s[:a]+'''// The split predicate only sees tickets and enqueue markers on q.
// Hash collisions merely cause another predicate check. Pacing is global
// and deliberately uses its own wakeup policy and separate mutexes.
#define V9_SPLIT_COUNT 64u
static PaceStripe g_split_stripes[V9_SPLIT_COUNT] = {
    [0 ... V9_SPLIT_COUNT-1] = { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0 }
};
static inline PaceStripe *split_for(void *q) {
    uintptr_t x=(uintptr_t)q>>4;
    x ^= x>>9;
    x *= (uintptr_t)0x9e3779b97f4a7c15ull;
    return &g_split_stripes[x>>58];
}
static inline void signal_split_stripe(PaceStripe *split) {
    if (__builtin_expect(__atomic_load_n(&split->waiters,__ATOMIC_SEQ_CST)>0,0)) {
        pthread_mutex_lock(&split->mtx);
        pthread_cond_broadcast(&split->cv);
        pthread_mutex_unlock(&split->mtx);
    }
}
static inline void signal_split_waiters_if_any(void *q) {
    __atomic_thread_fence(__ATOMIC_SEQ_CST);
    if (q) signal_split_stripe(split_for(q));
    else for (unsigned i=0;i<V9_SPLIT_COUNT;i++) signal_split_stripe(&g_split_stripes[i]);
}

'''+s[b:]
assert s.count('signal_split_waiters_if_any();')==5
for arg in ['q','q','completed_q','multi_q ? NULL : single_q','NULL']:
    s=s.replace('signal_split_waiters_if_any();','signal_split_waiters_if_any('+arg+');',1)
s=s.replace('    uint64_t deadline=uptime_ns()+SPLIT_WAIT_TIMEOUT_NS;', '    PaceStripe *split=split_for(q);\n    uint64_t deadline=uptime_ns()+SPLIT_WAIT_TIMEOUT_NS;')
s=s.replace('&g_split_mtx','&split->mtx').replace('&g_split_waiters','&split->waiters').replace('&g_split_cv','&split->cv')
p.write_text(s)
