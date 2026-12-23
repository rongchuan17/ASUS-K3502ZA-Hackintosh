"""v4.25, isolated build for a CPU-only lifecycle harness. No install."""
from pathlib import Path
import subprocess as sp,hashlib,difflib,shutil,json
r=Path(__file__).resolve().parents[1];a=r/'证据';t=r/'工具'
base=next(r.parent.glob('33-v9be2多队列*'));prev=base/'候选/metal-v424'
dst=r/'候选/metal-v425';lib='libv9mtlinitfix.dylib'
system=Path('/Library/GPUBundles/V9AV1')/lib
current=next((r.parent/'07-增量诊断').glob('20261214-v9bb-审计19*/userland-v9mtlinitfix-v417'))
def check(b,m):
 if not b:raise ValueError(m)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def exports(p):return sorted(sp.check_output(['/usr/bin/nm','-gjU',p],text=True).splitlines())
def sub(s,x,y):
 check(s.count(x)==1,x);return s.replace(x,y)
def make():
 for line in (base/'SHA256SUMS.txt').read_text().splitlines():
  h,p=line.split('  ',1);check(sha(base/p)==h,p)
 check(sha(system)==sha(current/lib)=='cb9234403711f18bd500b5bc197cce92537b56bea094332b8586f7bf3131ed88','system')
 check(not dst.exists(),'preserve existing build')
 shutil.copytree(prev/'source',dst/'source')
 q=dst/'source/queue-candidate.m';old=s=q.read_text()
 s=sub(s,'v4.24 multi-queue notification candidate','v4.25 queue handoff candidate')
 s=sub(s,'"v4.24"','"v4.25"')
 s=sub(s,'getenv("V9MTL_V424_FORCE")','getenv("V9MTL_V425_FORCE")')
 sig='static bool queue_conflict_locked(void *q, uint8_t mask, bool any, uint64_t before) {'
 s=sub(s,sig,'''// Call only while holding g_eng_lock. Preserve the hazard outcome separately.
static bool queue_conflict_state_locked(void *q, uint8_t mask, bool any, uint64_t before, bool *blocked) {''')
 s=sub(s,'    if(queue_has_dependency_hazard_locked(q,NULL))return false;', '''    const bool hazard = queue_has_dependency_hazard_locked(q,NULL);
    if (blocked) *blocked = hazard;
    if (hazard) return false;''')
 key='static bool has_opposite_q_inflight_locked('
 s=sub(s,key,sig+'''
    return queue_conflict_state_locked(q,mask,any,before,NULL);
}

'''+key)
 sig='static uint64_t reserve_q_inflight(void *q, void *cb, uint8_t mask, bool can_publish, bool event_wait) {'
 s=sub(s,sig,'''static uint64_t reserve_q_handoff(void *q, void *cb, uint8_t mask, bool can_publish, bool event_wait, bool *pending) {
    if (pending) *pending = false;''')
 s=sub(s,'''    signal_split_waiters_if_any();
    if (wake_pace) signal_all_pace_stripes_if_any();
    return ticket;
}''','''    // With an ordinary new ticket, every existing waiter has an earlier
    // cutoff. Only a new hazard can invalidate its conflict predicate.
    if (wake_pace) {
        signal_split_waiters_if_any();
        signal_all_pace_stripes_if_any();
    }
    return ticket;
}

static inline __attribute__((unused)) uint64_t reserve_q_inflight(void *q, void *cb, uint8_t mask, bool can_publish, bool event_wait) {
    return reserve_q_handoff(q,cb,mask,can_publish,event_wait,NULL);
}''')
 s=sub(s,'    bool wake_pace = event_wait || n->enqueue_pending || !can_publish;', '''    if (pending) *pending = n->enqueue_pending;
    bool wake_pace = event_wait || n->enqueue_pending || !can_publish;''')
 s=sub(s,'    void *q=NULL;uint64_t ticket=0;', '    void *q=NULL;uint64_t ticket=0;bool pending=false;')
 s=sub(s,'''        ticket=reserve_q_inflight(q,(void*)self,mask,wake!=0,snap.has_ev_wait!=0);
        if(ticket)take_cb_snapshot(self,NULL);else record_cb_enqueued(self,q);''','''        ticket=reserve_q_handoff(q,(void*)self,mask,wake!=0,snap.has_ev_wait!=0,&pending);
        if(!ticket)record_cb_enqueued(self,q);''')
 s=sub(s,'''    if(ticket)__atomic_fetch_add(&g_stat_submit_handoffs,1ull,__ATOMIC_RELAXED);
    if (ticket && g_sel_addCompletedHandler) {''','''    if (ticket && g_sel_addCompletedHandler) {''')
 s=sub(s,'''        ((void(*)(id,SEL,void(^)(id<MTLCommandBuffer>)))objc_msgSend)(self,g_sel_addCompletedHandler,handler);''','''        // Registration precedes native submission. Preserve the CB marker until
        // successful registration. Never infer cancellation after entering commit.
        @try {
            ((void(*)(id,SEL,void(^)(id<MTLCommandBuffer>)))objc_msgSend)(self,g_sel_addCompletedHandler,handler);
        } @catch (id error) {
            // Cancel precisely the unsubmitted reservation, then propagate.
            complete_q_inflight(ticket);
            @throw;
        }''')
 s=sub(s,'''    if (!snap.has_ev_wait && (mask || snap.is_signal_only)) {
        os_unfair_lock_lock(&g_eng_lock);
        bool hazard=queue_has_dependency_hazard_locked(q,NULL);
        os_unfair_lock_unlock(&g_eng_lock);
        if(ticket && !hazard)wait_queue_inflight(q,mask,snap.is_signal_only,ticket);
        else __atomic_fetch_add(&g_stat_dependency_skips,1ull,__ATOMIC_RELAXED);
    }
    call_native_commit_preserving_tls(self,cmd);
    if(wake)publish_q_inflight(ticket);
    else if(t_deferred_submit)t_deferred_submit->ticket=ticket;''','''    if (ticket) {
        take_cb_snapshot(self,NULL);
        __atomic_fetch_add(&g_stat_submit_handoffs,1ull,__ATOMIC_RELAXED);
    }
    if (!snap.has_ev_wait && (mask || snap.is_signal_only)) {
        bool hazard=false, conflict=false;
        if (ticket) {
            os_unfair_lock_lock(&g_eng_lock);
            conflict=queue_conflict_state_locked(q,mask,snap.is_signal_only,ticket,&hazard);
            os_unfair_lock_unlock(&g_eng_lock);
        }
        // Contended cases still recheck under the original condition mutex.
        if (conflict) wait_queue_inflight(q,mask,snap.is_signal_only,ticket);
        else if (!ticket || hazard) __atomic_fetch_add(&g_stat_dependency_skips,1ull,__ATOMIC_RELAXED);
    }
    call_native_commit_preserving_tls(self,cmd);
    if (wake) {
        // A normal reservation was already eligible and has no enqueue marker.
        if (pending) publish_q_inflight(ticket);
    } else if (t_deferred_submit) t_deferred_submit->ticket=ticket;''')
 q.write_text(s)
 (dst/'v424-v425.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),fromfile='a/source/queue-candidate.m',tofile='b/source/queue-candidate.m')))
 sp.run(['/usr/bin/clang','-O2','-dynamiclib','-fblocks','-fno-objc-arc','-framework','Foundation','-framework','IOSurface','-framework','Metal','-framework','CoreFoundation','-install_name',str(system),q,'-o',dst/lib],check=True)
 for args in [['-s','-','--force'],['--verify','--strict']]:sp.run(['/usr/bin/codesign',*args,dst/lib],check=True)
 check(exports(dst/lib)==exports(system)==exports(prev/lib),'exports')
 print(json.dumps(dict(exports=len(exports(system)),system=sha(system),candidate=sha(dst/lib),prior=sha(prev/lib),installed=False,source=sha(q)),indent=2))
if __name__=='__main__':make()
