from pathlib import Path
import difflib
root=next(Path('..').glob('67-*'))
old=(root/'候选/source/queue-candidate.m').read_text()
s=old.replace('v4.34','v4.35').replace('V9MTL_V434_FORCE','V9MTL_V435_FORCE')
def fields(x):
 for k in ['mtx','cv','waiters','lanes','overflow']:x=x.replace('g_split_'+k,'bucket->'+k)
 return x
a=s.index('static pthread_mutex_t   g_split_mtx')
b=s.index('static SplitLane *join_split_lane',a)
c=s.index('\ntypedef struct {',b)
s=s[:a]+'''// A queue keeps the same bucket throughout its lifetime. No nested bucket locks.
typedef struct {void *q; unsigned users; pthread_cond_t cv;} SplitLane;
typedef struct __attribute__((aligned(64))) {
    pthread_mutex_t mtx;
    int waiters;
    unsigned overflow;
    pthread_cond_t cv;
    SplitLane lanes[32];
} SplitBucket;
enum { SplitCount=16 };
static SplitBucket splitBuckets[SplitCount]={
    [0 ... SplitCount-1]={PTHREAD_MUTEX_INITIALIZER,0,0,PTHREAD_COND_INITIALIZER,
        {[0 ... 31]={NULL,0,PTHREAD_COND_INITIALIZER}}}
};
static inline unsigned split_index(void *q){
    uintptr_t v=(uintptr_t)q;
    v^=v>>16;v^=v>>8;v^=v>>4;
    return v&15;
}
'''+fields(s[b:c]).replace('join_split_lane(void','join_split_lane(SplitBucket *bucket,void').replace('leave_split_lane(SplitLane','leave_split_lane(SplitBucket *bucket,SplitLane')+s[c:]
a=s.index('static inline void signal_split_waiters_if_any')
b=s.index('\n}',a)
s=s[:a]+fields(s[a:b]).replace('    if (__builtin_expect','''    const unsigned first=q?split_index(q):0;
    const unsigned end=q?first+1:SplitCount;
    for(unsigned j=first;j<end;++j){
    SplitBucket *bucket=&splitBuckets[j];
    if (__builtin_expect''')+'\n    }'+s[b:]
a=s.index('static void wait_queue_inflight(');b=s.index('\n}',a)
s=s[:a]+fields(s[a:b]).replace('    bool counted=false;', '    SplitBucket *bucket=&splitBuckets[split_index(q)];\n    bool counted=false;').replace('join_split_lane(q)','join_split_lane(bucket,q)').replace('leave_split_lane(lane)','leave_split_lane(bucket,lane)')+s[b:]
Path('候选/source/queue-candidate.m').write_text(s)
Path('证据/changes.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True))))
t=(root/'工具/test.m').read_text()
a=t.index('    until(&g_split_waiters,count);');b=t.index('    uint64_t begin=',a)
t=t[:a]+'''#if LANE
    int expected[SplitCount]={};
    for(int i=0;i<count;i++)++expected[split_index(ws[i].q)];
    for(int i=0;i<SplitCount;i++){
        until(&splitBuckets[i].waiters,expected[i]);
        pthread_mutex_lock(&splitBuckets[i].mtx);
        pthread_mutex_unlock(&splitBuckets[i].mtx);
    }
#else
    until(&g_split_waiters,count);
    pthread_mutex_lock(&g_split_mtx);
    pthread_mutex_unlock(&g_split_mtx);
#endif
'''+t[b:]
a=t.index('    assert(!g_split_waiters');b=t.index('    printf(',a)
t=t[:a]+'''    assert(!g_q_nodes && prev==g_stat_split_timeouts);
#if LANE
    for(int j=0;j<SplitCount;j++){
        SplitBucket *b=&splitBuckets[j];
        assert(!b->waiters&&!b->overflow);
        for(int i=0;i<32;i++)assert(!b->lanes[i].q&&!b->lanes[i].users);
    }
#else
    assert(!g_split_waiters);
#endif
'''+t[b:]
a=t.index('static void coexist');b=t.index('#endif',a)
t=t[:a]+fields(t[a:b]).replace('Worker ws[2]', 'SplitBucket *bucket=&splitBuckets[split_index(queues+32)];\n    Worker ws[2]').replace('join_split_lane(queues+i)','join_split_lane(bucket,queues+i)').replace('leave_split_lane(held','leave_split_lane(bucket,held')+t[b:]
Path('工具/test.m').write_text(t)
