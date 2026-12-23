#include <assert.h>
#include <unistd.h>
static int qs[5],ids[64];
enum {R=1<<ENGINE_RCS,C=1<<ENGINE_CCS};
static CbTrackSlot *track(int i){
 CbTrackSlot *s=find_or_alloc_cb_locked(ids+i,qs,true,NULL,NULL);
 assert(s);s->engine_mask=R;s->engine=ENGINE_RCS;return s;
}
static uint64_t take(int i){
 os_unfair_lock_lock(&g_eng_lock);
 uint64_t t=cross_reserve_locked(qs,ids+i,4);
 os_unfair_lock_unlock(&g_eng_lock);return t;
}
static void resetAll(void){
 while(g_q_nodes)complete_q_inflight(g_q_nodes->ticket);
 while(g_cb_nodes)assert(take_cb_snapshot((id)g_cb_nodes->state.cb,NULL));
 memset(g_q_profiles,0,sizeof g_q_profiles);
}
static void setup(int local,int other){
 for(int i=0;i<local+other;i++)assert(reserve_q_inflight(qs+(i>=local),ids+i,i<local?R:C,true,false));
}
static int ready,go;
static uint64_t wins[16];
static void *runner(void *arg){
 int i=(int)(uintptr_t)arg;
 __atomic_fetch_add(&ready,1,__ATOMIC_RELEASE);
 while(!__atomic_load_n(&go,__ATOMIC_ACQUIRE))usleep(50);
 wins[i]=take(32+i);return NULL;
}
int main(void){@autoreleasepool {
 setup(4,6);
 CbTrackSlot *s=track(32);
 uint64_t saved=g_q_gen;
 assert(mq_pace_should_wait_locked(qs,3,4,0,10,true,true,uptime_ns(),NULL,NULL));
 uint64_t ticket=0;
 pace_multi_queue_inflight(qs,3,ids+32,&ticket);
 assert(ticket==saved+1 && g_q_nodes->ticket==ticket && !g_stat_mq_pace_waits);
 assert(queue_conflict_locked(qs,C,false,UINT64_MAX));
 assert(!queue_conflict_locked(qs,R,false,UINT64_MAX));
 assert(!take(32));complete_q_inflight(ticket);
 for(unsigned b=0;b<8192;b++){
  s->engine=(b&1024)?ENGINE_CCS:ENGINE_RCS;s->enqueue_order=(b>>11)&1;s->has_overflow_managed_write=(b>>12)&1;
  s->has_ev_wait=b&1;s->explicitly_enqueued=(b>>1)&1;s->is_signal_only=(b>>2)&1;
  s->needs_split_wait=(b>>3)&1;s->has_ccs_dirty=(b>>4)&1;s->has_tail_bcs_sync=(b>>5)&1;
  s->engine_mask=(b&64)?R|C:R;
  g_q_nodes->eligible=!(b&128);g_q_nodes->dependency_hazard=(b>>8)&1;g_q_nodes->enqueue_pending=(b>>9)&1;
  uint64_t t=take(32);assert(!!t==!b);if(t)complete_q_inflight(t);
 }
 resetAll();
 unsigned cases=0;
 for(int i=0;i<=10;i++)for(int j=0;j<=18;j++)for(int mask=0;mask<16;mask++){
  setup(i,j);track(32);
  if(j)g_q_nodes->engine_mask=mask;
  bool should=i>=4&&i<8&&j>0&&i+j<16&&mask==C;
  uint64_t t=take(32);assert(!!t==should);cases++;resetAll();
 }
 setup(4,6);
 for(int i=0;i<16;i++)track(32+i);
 for(int r=0;r<8;r++){
  ready=go=0;pthread_t th[16];
  for(int i=0;i<16;i++)assert(!pthread_create(th+i,NULL,runner,(void*)(uintptr_t)i));
  while(__atomic_load_n(&ready,__ATOMIC_ACQUIRE)<16)usleep(50);
  __atomic_store_n(&go,1,__ATOMIC_RELEASE);
  int got=0;
  for(int i=0;i<16;i++){assert(!pthread_join(th[i],NULL));got+=!!wins[i];}
  assert(got==4);
  for(int i=0;i<16;i++)if(wins[i])complete_q_inflight(wins[i]);
 }
 resetAll();setup(4,6);track(32);
 uint64_t now=uptime_ns();
 QueuePaceProfile *qp=find_q_with_change_locked(qs+1,now,NULL);
 qp->last_shallow_ns=now;qp->shallow_hits=5;
 assert(has_active_shallow_peer_locked(qs,now,NULL));
 uint64_t before=g_stat_mq_pace_timeouts;
 ticket=0;
 pace_multi_queue_inflight(qs,3,ids+32,&ticket);
 assert(!ticket && g_stat_mq_pace_timeouts==before+1);
 resetAll();setup(4,6);track(32);
 ticket=0;
 pace_multi_queue_inflight(qs,3,NULL,&ticket);
 assert(!ticket && g_stat_mq_pace_timeouts==before+2);
 resetAll();assert(!g_q_nodes&&!g_cb_nodes);
 printf("PASS masks=%u flags=8192 concurrent=8x16\n",cases);
}}
