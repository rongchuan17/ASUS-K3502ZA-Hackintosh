#include "queue-candidate.m"
#include <assert.h>
#include <stdio.h>
#include <unistd.h>
typedef void(^Notify)(id<MTLCommandBuffer>);
static int token[128];
static id fault;
@interface CPUBuffer : NSObject {
@public
    Notify handler;
    void *queue;
    int mode,nativeCount;
    uint8_t wake;
    MTLCommandBufferStatus state;
}
@end
@implementation CPUBuffer
-(id)commandQueue{return (id)queue;}
-(MTLCommandBufferStatus)status{return state;}
-(void)addCompletedHandler:(Notify)b {
    if(mode==1)@throw fault;
    assert(!handler);handler=[b copy];
}
-(void)dealloc { [handler release];[super dealloc]; }
@end
static void finish(CPUBuffer *b,MTLCommandBufferStatus status){
    Notify n=b->handler;assert(n);b->handler=nil;b->state=status;
    n((id<MTLCommandBuffer>)b);[n release];
}
static void submit(id self,SEL cmd){
    CPUBuffer *b=self;assert(t_committing_cb==(void*)b);b->nativeCount++;
    if(b->mode==2)@throw fault;
    if(b->mode==3)finish(b,MTLCommandBufferStatusError);
}
static BOOL submitAndWait(id self,SEL cmd){hook_cb_commit(self,cmd);return ((CPUBuffer*)self)->mode!=4;}
static BOOL deadline(id self,SEL cmd,uint64_t ticks){assert(ticks==37);return submitAndWait(self,cmd);}
static const uint8_t R=1u<<ENGINE_RCS,C=1u<<ENGINE_CCS;
static void mark(CPUBuffer *b,uint8_t mask,bool explicitQueue,bool event,bool signal){
    os_unfair_lock_lock(&g_eng_lock);
    CbTrackSlot *s=find_or_alloc_cb_locked(b,b->queue,true,NULL,NULL);
    assert(s);s->engine_mask=mask;s->engine=mask==C?ENGINE_CCS:ENGINE_RCS;
    s->has_ev_wait=event;s->is_signal_only=signal;
    os_unfair_lock_unlock(&g_eng_lock);
    if(explicitQueue)record_cb_enqueued(b,b->queue);
}
static void init(void){
    fault=@"fixture controlled failure";
    g_sel_commandQueue=@selector(commandQueue);
    g_sel_addCompletedHandler=@selector(addCompletedHandler:);
    g_ivar_wakeOnCommit=ivar_getOffset(class_getInstanceVariable([CPUBuffer class],"wake"));
    assert(g_ivar_wakeOnCommit>0);
    g_orig_cb_commit=submit;g_orig_cb_commitAndWait=submitAndWait;g_orig_cb_commitAndWaitDeadline=deadline;
    assert(!is_enginesync_disabled_live());
}
static CPUBuffer* make(int i){
    CPUBuffer*b=[CPUBuffer new];b->queue=&token[i];b->wake=1;return b;
}
static void assert_empty(void){
    assert(!g_q_nodes&&!g_cb_nodes&&!t_committing_cb&&!t_deferred_submit&&!g_split_waiters);
}
#ifdef MEASURE
static void events(void){
    CPUBuffer*b=make(0);
    for(int e=0;e<2;e++){
        b->mode=1;b->nativeCount=0;mark(b,R,e,false,false);
        CbTrackSlot *s=g_cb_nodes?&g_cb_nodes->state:NULL;assert(s);
        uint64_t seq=s->seq,order=s->enqueue_order,prior=g_stat_submit_handoffs;
        CFStringRef marker=CFStringCreateWithFormat(NULL,NULL,CFSTR("tracked-%p-%d"),b,e);
        CFIndex orig=CFGetRetainCount(marker);
        s->managed_writes[0]=(void*)CFRetain(marker);s->managed_count=1;
        bool caught=false;
        @try{hook_cb_commit(b,NULL);}@catch(id err){caught=err==fault;}
        assert(caught&&!b->nativeCount&&!b->handler&&!t_committing_cb);
        printf("registration explicit=%d stale=%d marker=%d counted=%llu\n",e,!!g_q_nodes,!!g_cb_nodes,g_stat_submit_handoffs-prior);
#if VER>=425
        assert(!g_q_nodes&&g_cb_nodes&&g_stat_submit_handoffs==prior);
        assert(g_cb_nodes->state.seq==seq&&g_cb_nodes->state.enqueue_order==order&&g_cb_nodes->state.explicitly_enqueued==e);
        assert(CFGetRetainCount(marker)==orig+1);
        b->mode=0;hook_cb_commit(b,NULL);assert(b->nativeCount==1&&g_q_nodes&&!g_q_nodes->enqueue_pending);
        finish(b,MTLCommandBufferStatusCompleted);
#else
        assert(g_q_nodes&&!g_cb_nodes&&g_stat_submit_handoffs==prior+1);
        clear_inflight_identity(b,false);
#endif
        assert(CFGetRetainCount(marker)==orig);CFRelease(marker);assert_empty();
    }
    b->mode=2;mark(b,R,false,false,false);
    bool raised=false;
    @try{hook_cb_commit(b,NULL);}@catch(id err){raised=err==fault;}
    assert(raised&&g_q_nodes&&b->handler&&!t_committing_cb);
    finish(b,MTLCommandBufferStatusError);assert_empty();
    b->mode=3;mark(b,R,true,false,false);hook_cb_commit(b,NULL);assert_empty();
    int cases=0;
    for(unsigned f=0;f<4;f++)for(int mask=0;mask<4;mask++)for(int path=0;path<5;path++)for(int signal=0;signal<2;signal++){
        b->mode=path==4?4:0;b->wake=path==0;b->nativeCount=0;
        mark(b,mask<<1,f&1,f&2,signal);
        if(path<2)hook_cb_commit(b,NULL);
        if(path==2)assert(hook_cb_commitAndWait(b,NULL));
        if(path==3)assert(hook_cb_commitAndWaitDeadline(b,NULL,37));
        if(path==4)assert(!hook_cb_commitAndWaitDeadline(b,NULL,37));
        assert(g_q_nodes&&!g_cb_nodes&&b->nativeCount==1&&b->handler);
        bool published=path==0||path==2||path==3;
        assert(g_q_nodes->eligible==published&&!!g_q_nodes->enqueue_pending==(!published&&(f&1)));
        assert(!!g_q_nodes->dependency_hazard==!!(f&2));
        finish(b,(cases&1)?MTLCommandBufferStatusCompleted:MTLCommandBufferStatusError);assert_empty();cases++;
    }
    b->mode=0;b->wake=1;
    mark(b,R,false,false,false);
    normal_lock=split_lock=notifier=publish=0;
    hook_cb_commit(b,NULL);finish(b,MTLCommandBufferStatusCompleted);
    printf("normal lifecycle engine_lock=%llu split_lock=%llu split_signal_check=%llu publish=%llu cases=%d\n",normal_lock,split_lock,notifier,publish,cases);
    assert_empty();[b release];
}
static void *entry(void *p){@autoreleasepool{hook_cb_commit((id)p,NULL);}return NULL;}
static void contend(void){
    CPUBuffer*b=make(0);void*q=b->queue;unsigned runs=0;
    for(int trial=0;trial<12;trial++)for(int which=0;which<4;which++){
        uint64_t blocked=reserve_q_inflight(q,&token[8],C,true,false);
        b->nativeCount=0;mark(b,R,false,false,false);
        pthread_t th;assert(!pthread_create(&th,NULL,entry,b));
        uint64_t deadline=uptime_ns()+180000000ull;
        while(!__atomic_load_n(&g_split_waiters,__ATOMIC_SEQ_CST)){assert(uptime_ns()<deadline);usleep(30);}
        pthread_mutex_lock(&g_split_mtx);pthread_mutex_unlock(&g_split_mtx);
        uint64_t extra=reserve_q_inflight(q,&token[10],R,true,false);
        uint64_t hazard=0;
        if(which==0)complete_q_inflight(blocked);
        if(which==1)hazard=reserve_q_inflight(q,&token[9],R,true,true);
        if(which==2)hazard=reserve_q_inflight(q,&token[9],R,false,false);
        if(which==3)record_cb_enqueued((id)&token[9],q);
        assert(!pthread_join(th,NULL));assert(b->nativeCount==1&&b->handler&&!g_stat_split_timeouts);
        finish(b,MTLCommandBufferStatusCompleted);
        if(which)complete_q_inflight(blocked);
        if(hazard)complete_q_inflight(hazard);
        if(which==3)take_cb_snapshot((id)&token[9],NULL);
        complete_q_inflight(extra);assert_empty();runs++;
    }
    printf("split_wait_pairs=%u entered=%llu timeouts=%llu\n",runs,g_stat_split_waits,g_stat_split_timeouts);
    [b release];
}
int main(void){@autoreleasepool{init();events();contend();puts("PASS");}}
#endif
