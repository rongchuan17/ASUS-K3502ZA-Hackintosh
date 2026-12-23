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
static void *waiter(void *unused) {pace_multi_queue_inflight(q,3);return NULL;}
int main(void) { @autoreleasepool {
 assert(pace_stripe_idx(q)!=pace_stripe_idx(peer));
 Stub *cb=[Stub new];
 for(int mode=0;mode<6;mode++)for(int i=0;i<8;i++) {
  setup(3,1u<<ENGINE_RCS);
  pthread_t t;assert(!pthread_create(&t,NULL,waiter,NULL));
  PaceStripe *st=&g_pace_stripes[pace_stripe_idx(q)];
  uint64_t limit=uptime_ns()+100000000;
  while(!__atomic_load_n(&st->waiters,__ATOMIC_SEQ_CST)) {assert(uptime_ns()<limit);usleep(50);}
  // Mutex handoff after waiter registration ensures it is actually asleep.
  pthread_mutex_lock(&st->mtx);pthread_mutex_unlock(&st->mtx);
  uint64_t start=uptime_ns();
  switch(mode) {
   case 0:record_cb_enqueued(cb,peer);break;
   case 1:note_cb_event_wait(cb);break;
   case 2:complete_q_inflight(g_q_nodes->ticket);break;
   case 3:complete_q_inflight(g_q_nodes->next->ticket);break;
   case 4:clear_inflight_identity(&token[300],false);break;
   case 5:signal_all_pace_stripes_if_any(); break;
  }
  pthread_join(t,NULL);
  printf("wake,%d,%d,%.4f,%llu\n",mode,i,(uptime_ns()-start)/1e6,g_stat_mq_pace_timeouts);
  reset(cb);
 }
 for (int mask=0;mask<8;mask++)for(int hazard=0;hazard<4;hazard++)for(int count=1;count<=5;count++){
  setup(count,mask);
  g_q_nodes->dependency_hazard=hazard==1;
  g_q_nodes->enqueue_pending=hazard==2;
  g_q_nodes->eligible=hazard!=3;
  bool decision=mq_pace_should_wait_locked(q,3,4,0,0,false,false,uptime_ns());
  printf("case,%d,%d,%d,%d\n",mask,hazard,count,decision);
  reset(cb);
 }
 [cb release];
}}
