from pathlib import Path
p=Path('候选/source/queue-candidate.m')
s=next(Path('..').glob('44-*/候选/metal-v430/source/queue-candidate.m')).read_text()
s=s.replace('"v4.30"','"v4.34"').replace('getenv("V9MTL_V430_FORCE")','getenv("V9MTL_V434_FORCE")')
s=s.replace('static int               g_split_waiters = 0;', '''static int               g_split_waiters = 0;
// All membership changes and signals are protected by g_split_mtx.
// Queue pointers are opaque identities and are never dereferenced here.
typedef struct {void *q; unsigned users; pthread_cond_t cv;} SplitLane;
static SplitLane g_split_lanes[32] = {
    [0 ... 31] = {NULL,0,PTHREAD_COND_INITIALIZER}
};
static unsigned g_split_overflow;
static SplitLane *join_split_lane(void *q) {
    SplitLane *freeLane=NULL;
    for(unsigned i=0;i<32;++i){
        SplitLane *l=&g_split_lanes[i];
        if(l->users && l->q==q){++l->users;return l;}
        if(!l->users && !freeLane)freeLane=l;
    }
    if(freeLane){freeLane->q=q;freeLane->users=1;}
    else ++g_split_overflow;
    return freeLane;
}
static void leave_split_lane(SplitLane *l) {
    if(!l)--g_split_overflow;
    else if(!--l->users)l->q=NULL;
}''')
s=s.replace('void signal_split_waiters_if_any(void)', 'void signal_split_waiters_if_any(void *q)').replace('        pthread_cond_broadcast(&g_split_cv);','''        for(unsigned i=0;i<32;++i){
            SplitLane *l=&g_split_lanes[i];
            if(l->users && (!q || l->q==q))pthread_cond_broadcast(&l->cv);
        }
        // Overflow waiters can coexist with a lane for the same queue.
        if(g_split_overflow)pthread_cond_broadcast(&g_split_cv);''')
assert s.count('signal_split_waiters_if_any();')==5
for arg in ['q','q','completed_q','multi_q ? NULL : single_q','NULL']:
 s=s.replace('signal_split_waiters_if_any();',f'signal_split_waiters_if_any({arg});',1)
s=s.replace('        pthread_cond_timedwait_relative_np(&g_split_cv,&g_split_mtx,&rel);','''        SplitLane *lane=join_split_lane(q);
        pthread_cond_timedwait_relative_np(lane?&lane->cv:&g_split_cv,&g_split_mtx,&rel);
        leave_split_lane(lane);''')
assert s.count('join_split_lane(q)')==1
p.write_text(s)
