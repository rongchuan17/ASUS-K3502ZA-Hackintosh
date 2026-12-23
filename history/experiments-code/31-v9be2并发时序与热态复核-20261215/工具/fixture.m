#include "queue-candidate.m"
#include <assert.h>
typedef void (^Handler)(id<MTLCommandBuffer>);
@interface FakeBuffer : NSObject {
@public Handler before;
@public NSUInteger callbacks;
@public MTLCommandBufferStatus state;
}
@end
@implementation FakeBuffer
- (MTLCommandBufferStatus)status { return state; }
- (void)addCompletedHandler:(Handler)block {assert(!before);before=[block copy];callbacks++;}
- (void)dealloc {[before release];[super dealloc];}
@end
static int keys[512];
static void *q=&keys[0],*peer=&keys[51];
static const uint8_t renderMask=1u<<ENGINE_RCS,computeMask=1u<<ENGINE_CCS;
static void *waiter(void *unused){pace_multi_queue_inflight(q,3);return NULL;}
static void seed(void){
 memset(g_q_profiles,0,sizeof(g_q_profiles));
 QueuePaceProfile *p=find_or_alloc_q_profile_locked(peer,uptime_ns());
 p->last_shallow_ns=uptime_ns();p->shallow_hits=6;
}
static void reset(void){
 clear_queue_inflight(q);clear_queue_inflight(peer);
 assert(!g_q_nodes&&!g_cb_nodes);
}
static void exercise(FakeBuffer *cb,int mode,int i){
 seed();
 uint64_t other=reserve_q_inflight(peer,&keys[6],renderMask,true,false);
 uint64_t x=reserve_q_inflight(q,&keys[7],renderMask,true,false);
 uint64_t y=reserve_q_inflight(q,&keys[8],renderMask,true,false);
 uint64_t ticket=reserve_q_inflight(q,cb,renderMask,true,false);
 assert(other&&x&&y&&ticket);
 uint64_t t0=g_stat_mq_pace_timeouts;
 pthread_t t;assert(!pthread_create(&t,NULL,waiter,NULL));
 PaceStripe *st=&g_pace_stripes[pace_stripe_idx(q)];
 uint64_t limit=uptime_ns()+100000000;
 while(!__atomic_load_n(&st->waiters,__ATOMIC_SEQ_CST)){assert(uptime_ns()<limit);usleep(30);}
 pthread_mutex_lock(&st->mtx);pthread_mutex_unlock(&st->mtx);
 uint64_t start=uptime_ns();
 cb->state=mode==2?MTLCommandBufferStatusError:MTLCommandBufferStatusCompleted;
#ifdef EARLY
 if(mode!=1)cb->before((id<MTLCommandBuffer>)cb);
 if(mode==3)cb->before((id<MTLCommandBuffer>)cb);
#endif
 pthread_join(t,NULL);
 double ms=(uptime_ns()-start)*1e-6;
 complete_q_inflight(x);complete_q_inflight(y);
 assert(g_q_nodes && g_q_nodes->ticket==ticket);
 assert(queue_conflict_locked(q,computeMask,false,UINT64_MAX));
 complete_q_inflight(ticket);
 assert(!queue_conflict_locked(q,computeMask,false,UINT64_MAX));
 printf("return,%d,%d,%.5f,%llu\n",mode,i,ms,g_stat_mq_pace_timeouts-t0);
 reset();
}
int main(void){@autoreleasepool{
 FakeBuffer *cb=[FakeBuffer new];
 g_sel_addCompletedHandler=@selector(addCompletedHandler:);
#ifdef EARLY
 CbTrackSlot s={0};s.engine_mask=renderMask;
 assert(!request_pace_observer_locked(&s));
 g_recent_pace_wait_ns=uptime_ns()-MQ_SHALLOW_WINDOW_NS-1;
 assert(!request_pace_observer_locked(&s));
 g_recent_pace_wait_ns=uptime_ns();
 s.has_ev_wait=1;assert(!request_pace_observer_locked(&s));s.has_ev_wait=0;
 s.explicitly_enqueued=1;assert(!request_pace_observer_locked(&s));s.explicitly_enqueued=0;
 s.engine_mask|=computeMask;assert(!request_pace_observer_locked(&s));s.engine_mask=renderMask;
 assert(request_pace_observer_locked(&s));assert(!request_pace_observer_locked(&s));
 observe_render_completion(cb);assert(cb->callbacks==1);
#endif
 for(int i=0;i<10;i++)for(int mode=0;mode<4;mode++)exercise(cb,mode,i);
#ifdef EARLY
 int count=0;
 for(int mask=0;mask<8;mask++)for(int h=0;h<8;h++)for(int status=0;status<=5;status++){
  uint64_t ticket=reserve_q_inflight(q,cb,mask,!(h&1),h&2);
  assert(ticket);
  g_q_nodes->enqueue_pending=!!(h&4);
  cb->state=(MTLCommandBufferStatus)status;
  cb->before((id<MTLCommandBuffer>)cb);
  assert(g_q_nodes->pace_finished==(mask==renderMask&&h==0&&status==4));
  assert(g_q_nodes->ticket==ticket);
  complete_q_inflight(ticket);assert(!g_q_nodes);count++;
 }
 assert(count==384);
 printf("matrix,%d\n",count);
#endif
 [cb release];
}}
