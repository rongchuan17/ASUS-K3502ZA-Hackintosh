from pathlib import Path
import difflib
orig=next(Path('..').glob('67-*/候选/source/queue-candidate.m')).read_text()
s=orig.replace('v4.34','v4.37').replace('V9MTL_V434_FORCE','V9MTL_V437_FORCE')
def sub(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
sub('static int              g_mq_pace_limit', 'static int              g_mq_cross_trial;\nstatic int              g_mq_pace_limit')
sub('    int mq_limit = MQ_PACE_DEFAULT_LIMIT;', '''    const char *cross = getenv("V9MTL_CROSS_TRIAL");
    __atomic_store_n(&g_mq_cross_trial, cross && !strcmp(cross,"1"), __ATOMIC_RELAXED);
    int mq_limit = MQ_PACE_DEFAULT_LIMIT;''')
sub('static void pace_multi_queue_inflight(void *q, uint32_t interactive_limit) {','''// Only called while holding g_eng_lock, after the normal pacing predicate
// would wait. Reserve in the same critical section so simultaneous callers
// cannot independently borrow the same extra render position.
static uint64_t cross_reserve_locked(void *q, void *cb, uint32_t limit) {
    if (!q || !cb || limit!=MQ_PACE_DEFAULT_BATCH_LIMIT || g_q_gen==UINT64_MAX) return 0;
    unsigned local=0, compute=0;
    for (QueueInflightNode *p=g_q_nodes;p;p=p->next) {
        if (!p->eligible || p->dependency_hazard || p->enqueue_pending || p->cb==cb || !p->q) return 0;
        if (p->pace_finished) continue;
        if (p->q==q) {
            if (p->engine_mask!=(1u<<ENGINE_RCS) || ++local>limit) return 0;
        } else {
            if (p->engine_mask!=(1u<<ENGINE_CCS)) return 0;
            ++compute;
        }
    }
    if (local!=limit || !compute) return 0;
    CbTrackSlot *state=find_or_alloc_cb_locked(cb,q,false,NULL,NULL);
    if (!state || state->q!=q || state->engine!=ENGINE_RCS || state->enqueue_order ||
        state->has_overflow_managed_write || state->engine_mask!=(1u<<ENGINE_RCS) ||
        state->has_ev_wait || state->explicitly_enqueued || state->is_signal_only ||
        state->needs_split_wait || state->has_ccs_dirty || state->has_tail_bcs_sync) return 0;
    QueueInflightNode *n=alloc_q_node_locked();
    if (!n) return 0;
    n->q=q; n->cb=cb; n->engine_mask=1u<<ENGINE_RCS; n->eligible=1;
    n->ticket=++g_q_gen; n->next=g_q_nodes; g_q_nodes=n;
    return n->ticket;
}

static void pace_multi_queue_inflight(void *q, uint32_t interactive_limit, void *trial_cb, uint64_t *ticket) {''')
a='interactive_mode, true, start_ns, NULL, &peer_change);'
sub(a,a+'''
    if (need && trial_cb && ticket && interactive_mode &&
        interactive_limit==MQ_PACE_DEFAULT_LIMIT && batch_limit==MQ_PACE_DEFAULT_BATCH_LIMIT &&
        total_min==MQ_PACE_DEFAULT_TOTAL_MIN && batch_total_min==MQ_PACE_DEFAULT_BATCH_TOTAL_MIN &&
        !has_active_shallow_peer_locked(q,start_ns,NULL)) {
        *ticket=cross_reserve_locked(q,trial_cb,batch_limit);
        if (*ticket) need=false;
    }''')
sub('pace_multi_queue_inflight(q, (uint32_t)mq_limit);','''void *trial_cb = mask==(1u<<ENGINE_RCS) && __atomic_load_n(&g_mq_cross_trial,__ATOMIC_RELAXED) ? (void *)self : NULL;
        pace_multi_queue_inflight(q, (uint32_t)mq_limit, trial_cb, &ticket);''')
sub('    ticket = reserve_q_handoff(q, (void *)self, mask,','    if (!ticket) ticket = reserve_q_handoff(q, (void *)self, mask,')
Path('候选/source/queue-candidate.m').write_text(s)
Path('证据/changes.diff').write_text(''.join(difflib.unified_diff(orig.splitlines(True),s.splitlines(True))))
