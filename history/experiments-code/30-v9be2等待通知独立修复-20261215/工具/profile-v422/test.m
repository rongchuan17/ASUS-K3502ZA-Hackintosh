// Logs the delay from a predicate transition to the waiter's actual return.
// Constructors are disabled in the test-only copies. No Metal device required.
#include "queue-candidate.m"
#include <assert.h>
@interface Stub : NSObject
-(id)commandQueue;
@end
@implementation Stub
-(id)commandQueue {return self;}
@end
static int token[700];
static void *q=&token[0],*peer=&token[51];
static void setup(int count, uint8_t mask) {
 g_mq_pace_interactive=1;
 QueuePaceProfile *p=find_or_alloc_q_profile_locked(peer,uptime_ns());
 p->last_shallow_ns=uptime_ns();p->shallow_hits=6;
 g_mq_pace_total_min=0;
 g_mq_pace_batch_total_min=MQ_PACE_DEFAULT_BATCH_TOTAL_MIN;
 g_sel_commandQueue=@selector(commandQueue);
 for(int i=0;i<count;i++) assert(reserve_q_inflight(q,&token[100+i],1u<<ENGINE_RCS,true,false));
 assert(reserve_q_inflight(peer,&token[300],mask,true,false));
}
static void reset(Stub *cb) {
 take_cb_snapshot(cb,NULL);
 clear_queue_inflight(q);clear_queue_inflight(peer);
 assert(!g_q_nodes&&!g_cb_nodes);
}
int main(void) { @autoreleasepool {
  Stub *cb=[Stub new];
  const char *names[]={"age","decay","held","second","batch"};
  for(int i=0;i<12;i++) for(int mode=0;mode<5;mode++){
    setup(mode==4?9:3,1u<<ENGINE_RCS);
    uint64_t start=uptime_ns();
    QueuePaceProfile *p=find_or_alloc_q_profile_locked(peer,start);
    p->last_decay_ns=start;
    p->last_shallow_ns=start;
    if(mode==0 || mode==3 || mode==4)
        p->last_shallow_ns=start-MQ_SHALLOW_WINDOW_NS+5000000ull;
    if(mode==1) {
        p->last_decay_ns=start-MQ_SHALLOW_DECAY_NS+5000000ull;
        p->shallow_hits=3;
    }
    if(mode==3){
        QueuePaceProfile *second=find_or_alloc_q_profile_locked(&token[52],start);
        second->last_shallow_ns=start;
        second->shallow_hits=6;
    }
    uint64_t before=g_stat_mq_pace_timeouts,c=g_stat_mq_pace_completed_wakes,w=g_stat_mq_pace_waits;
    pace_multi_queue_inflight(q,3);
    printf("%s,%d,%.4f,%llu,%llu,%llu\n",names[mode],i,(uptime_ns()-start)/1e6,
      g_stat_mq_pace_timeouts-before,g_stat_mq_pace_completed_wakes-c,g_stat_mq_pace_waits-w);
    reset(cb); clear_inflight_identity(&token[52],true);
    memset(g_q_profiles,0,sizeof(g_q_profiles));
  }
  [cb release];
}}
