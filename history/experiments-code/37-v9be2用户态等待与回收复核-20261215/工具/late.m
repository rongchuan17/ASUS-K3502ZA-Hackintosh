#include "lifecycle.m"
#include <dispatch/dispatch.h>
static dispatch_semaphore_t arrived,proceed,entered;
@interface PausedRegistration: CPUBuffer
@end
@implementation PausedRegistration
-(void)addCompletedHandler:(Notify)b{
    dispatch_semaphore_signal(arrived);
    assert(!dispatch_semaphore_wait(proceed,dispatch_time(DISPATCH_TIME_NOW,2*NSEC_PER_SEC)));
    @throw fault;
}
@end
static void *failing(void *obj){@autoreleasepool{
    bool caught=false;
    @try{hook_cb_commit((id)obj,NULL);}@catch(id x){caught=x==fault;}
    assert(caught&&!t_committing_cb);
} return NULL;}
static void nativeRecorder(id self,SEL cmd){
    dispatch_semaphore_signal(entered);
    submit(self,cmd);
}
static void *consumer(void*obj){@autoreleasepool{hook_cb_commit((id)obj,NULL);}return NULL;}
static void slow(int keep){
    PausedRegistration*b=[PausedRegistration new];b->queue=&token[0];b->wake=1;
    CPUBuffer*c=make(0);
    uint64_t old=keep?reserve_q_inflight(b->queue,&token[16],R,true,false):0;
    uint64_t before=g_stat_submit_handoffs,tmo=g_stat_split_timeouts;
    pthread_t a,d;
    mark(b,R,0,0,0);
    assert(!pthread_create(&a,NULL,failing,b));
    assert(!dispatch_semaphore_wait(arrived,dispatch_time(DISPATCH_TIME_NOW,NSEC_PER_SEC)));
    mark(c,C,0,0,0);
    assert(!pthread_create(&d,NULL,consumer,c));
    uint64_t stop=uptime_ns()+180000000;
    while(!__atomic_load_n(&g_split_waiters,__ATOMIC_SEQ_CST)){assert(uptime_ns()<stop);usleep(20);}
    pthread_mutex_lock(&g_split_mtx);pthread_mutex_unlock(&g_split_mtx);
    uint64_t later=reserve_q_inflight(b->queue,&token[15],R,true,false);
    assert(dispatch_semaphore_wait(entered,dispatch_time(DISPATCH_TIME_NOW,2*NSEC_PER_MSEC)));
    dispatch_semaphore_signal(proceed);
    assert(!pthread_join(a,NULL));
    if(keep){
        assert(dispatch_semaphore_wait(entered,dispatch_time(DISPATCH_TIME_NOW,10*NSEC_PER_MSEC)));
        complete_q_inflight(old);
    }
    assert(!dispatch_semaphore_wait(entered,dispatch_time(DISPATCH_TIME_NOW,100*NSEC_PER_MSEC)));
    assert(!pthread_join(d,NULL));
    assert(!b->nativeCount&&c->nativeCount==1&&g_stat_submit_handoffs==before+1&&g_stat_split_timeouts==tmo);
    assert(g_cb_nodes&&g_cb_nodes->state.cb==b);
    finish(c,MTLCommandBufferStatusCompleted);
    assert(g_q_nodes&&g_q_nodes->ticket==later&&!g_q_nodes->next);
    complete_q_inflight(later);take_cb_snapshot(b,NULL);assert_empty();
    [b release];[c release];
}
int main(void){@autoreleasepool{
 init();g_orig_cb_commit=nativeRecorder;
 arrived=dispatch_semaphore_create(0);proceed=dispatch_semaphore_create(0);entered=dispatch_semaphore_create(0);
 for(int i=0;i<24;i++)slow(i%2);
 printf("cancel_only=12 keep_older=12 waits=%llu timeouts=%llu\n",g_stat_split_waits,g_stat_split_timeouts);
 assert(g_stat_split_waits==24&&!g_stat_split_timeouts);
 CPUBuffer*c=make(0);
 uint64_t old=reserve_q_inflight(c->queue,&token[16],R,true,false);
 mark(c,C,0,0,0);
 uint64_t start=uptime_ns();hook_cb_commit(c,NULL);uint64_t elapsed=uptime_ns()-start;
 assert(elapsed>=SPLIT_WAIT_TIMEOUT_NS&&g_stat_split_timeouts==1&&c->nativeCount==1);
 finish(c,MTLCommandBufferStatusCompleted);
 assert(g_q_nodes&&g_q_nodes->ticket==old&&!g_q_nodes->next);
 complete_q_inflight(old);assert_empty();[c release];
 printf("deadline_ns=%llu timeout=1 old_preserved=1 native_calls=1\n",elapsed);
 dispatch_release(arrived);dispatch_release(proceed);dispatch_release(entered);
}}
