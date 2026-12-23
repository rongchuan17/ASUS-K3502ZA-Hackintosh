from pathlib import Path
s=next(Path('..').glob('208-*/候选/source/queue-candidate.m')).read_text()
def edit(a,b,n=1):
 global s
 assert s.count(a)==n,a
 s=s.replace(a,b)
edit('v4.40 same-queue pacing backoff','v4.41 queue-specific pacing notifications')
edit('"v4.40"','"v4.41"')
edit('} PaceStripe;', '''    uint64_t watched_depths;
} PaceStripe;
// Registration under the stripe mutex precedes the final locked predicate
// check. A stale bit can only cause an extra wake. Clear only on last exit.
static uint32_t pace_active_stripes;
static inline void pace_enter(PaceStripe *st, unsigned idx, unsigned total, unsigned batch) {
    uint64_t depths=(1ull<<total)|(1ull<<batch); // both bounded to 0..32
    __atomic_fetch_or(&st->watched_depths,depths,__ATOMIC_SEQ_CST);
    if (__atomic_fetch_add(&st->waiters,1,__ATOMIC_SEQ_CST)==0)
        __atomic_fetch_or(&pace_active_stripes,1u<<idx,__ATOMIC_SEQ_CST);
}
static inline void pace_leave(PaceStripe *st,unsigned idx) {
    if (__atomic_fetch_sub(&st->waiters,1,__ATOMIC_SEQ_CST)==1) {
        __atomic_fetch_and(&pace_active_stripes,~(1u<<idx),__ATOMIC_SEQ_CST);
        __atomic_store_n(&st->watched_depths,0,__ATOMIC_SEQ_CST);
    }
}''')
edit('        __atomic_fetch_add(&st->waiters, 1, __ATOMIC_SEQ_CST);','        pace_enter(st,pace_stripe_idx(q),total_min,batch_total_min);')
edit('            __atomic_fetch_sub(&st->waiters,1,__ATOMIC_SEQ_CST);','            pace_leave(st,pace_stripe_idx(q));')
edit('__atomic_fetch_sub(&st->waiters, 1, __ATOMIC_SEQ_CST);','pace_leave(st,pace_stripe_idx(q));',2)
edit('static void pace_render_completed(void *cb) {','''// After a single ordinary depth decrement only own depth, loss of
// the final peer, or crossing a sleeper's original floor can unblock it.
static void pace_depth_drop(void *q,void *first,bool mixed,uint32_t remaining) {
    uint32_t mask=__atomic_load_n(&pace_active_stripes,__ATOMIC_SEQ_CST);
    if (!mask) return;
    unsigned own=pace_stripe_idx(q);
    unsigned peer=(first && !mixed && first!=q)?pace_stripe_idx(first):own;
    uint64_t floor=remaining<32u?(1ull<<(remaining+1u)):0;
    while (mask) {
        unsigned i=__builtin_ctz(mask);
        mask &= mask-1;
        PaceStripe *st=&g_pace_stripes[i];
        if (i!=own && i!=peer && !(__atomic_load_n(&st->watched_depths,__ATOMIC_SEQ_CST)&floor)) continue;
        pthread_mutex_lock(&st->mtx);
        pthread_cond_broadcast(&st->cv);
        pthread_mutex_unlock(&st->mtx);
    }
}
static void pace_render_completed(void *cb) {''')
a=s.index('static void pace_render_completed(');b=s.index('static void observe_render_completion',a)
s=s[:a]+'''static void pace_render_completed(void *cb) {
    void *q=NULL,*first=NULL;
    uint32_t remaining=0;
    bool mixed=false, fallback=false;
    os_unfair_lock_lock(&g_eng_lock);
    for (QueueInflightNode *n=g_q_nodes; n; n=n->next) {
        if (n->cb != cb) continue;
        if (n->eligible && !n->dependency_hazard && !n->enqueue_pending &&
            !n->pace_finished && n->engine_mask == (1u << ENGINE_RCS)) {
            n->pace_finished = 1;
            if (__atomic_load_n(&pace_active_stripes,__ATOMIC_SEQ_CST)) q=n->q;
        }
        break;
    }
    if (q) {
        unsigned budget=64;
        for (QueueInflightNode *n=g_q_nodes; n; n=n->next) {
            if (!budget--) { fallback=true; break; }
            if (n->pace_finished) continue;
            if (!first) first=n->q;
            else if (first!=n->q) mixed=true;
            if (++remaining>=32 && mixed) break;
        }
    }
    os_unfair_lock_unlock(&g_eng_lock);
    if (fallback) signal_all_pace_stripes_if_any();
    else if (q) pace_depth_drop(q,first,mixed,remaining);
}
''' +s[b:]
a=s.index('        const uint32_t total=',s.index('static void complete_q_inflight('));b=s.index('    // Removing the real ticket',a)
s=s[:a]+'''        if (hazard) signal_all_pace_stripes_if_any();
        else pace_depth_drop(completed_q,first,mixed,remaining);
    }
'''+s[b:]
Path('候选/source/queue-candidate.m').write_text(s)
