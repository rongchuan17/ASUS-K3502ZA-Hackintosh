#include <assert.h>
static char keys[65536],bufs[128];static void *q[16];static uint64_t tickets[128];
static int done[8];static uint64_t latency[8];
static void *worker(void *ptr){
 unsigned i=(unsigned)(uintptr_t)ptr;tid=i;
 uint64_t start=uptime_ns();pace_multi_queue_inflight(q[i],3);
 latency[i]=uptime_ns()-start;__atomic_store_n(&done[i],1,__ATOMIC_SEQ_CST);return NULL;
}
static void run(void){
 pthread_t thr[8];memset(done,0,sizeof done);memset(wake,0,sizeof wake);
 memset(g_q_profiles,0,sizeof g_q_profiles);
 g_mq_pace_timeout_ms=100;g_stat_mq_pace_timeouts=g_stat_mq_pace_completed_wakes=0;
 for(unsigned i=0;i<40;i++)tickets[i]=reserve_q_inflight(q[i/5],bufs+i,1<<ENGINE_RCS,true,false);
 for(unsigned i=0;i<8;i++)assert(!pthread_create(&thr[i],NULL,worker,(void*)(uintptr_t)i));
 uint64_t start=uptime_ns();
 for(unsigned i=0;i<8;i++){
  PaceStripe *st=g_pace_stripes+i;
  while(!__atomic_load_n(&st->waiters,__ATOMIC_SEQ_CST)){assert(uptime_ns()-start<90000000);usleep(25);}
  pthread_mutex_lock(&st->mtx);pthread_mutex_unlock(&st->mtx);
 }
 for(unsigned i=0;i<8;i++){
   pace_render_completed(bufs+5*i);pace_render_completed(bufs+5*i+1);
   assert(!pthread_join(thr[i],NULL));
   for(unsigned j=i+1;j<8;j++)assert(!__atomic_load_n(&done[j],__ATOMIC_SEQ_CST));
 }
 assert(g_stat_mq_pace_timeouts==0&&g_stat_mq_pace_completed_wakes==8);
 unsigned total=0;for(unsigned i=0;i<8;i++)total+=wake[i];
 assert(total>=8);
 printf("threads 8 completed 8 timeouts 0 condition_returns %u\n",total);
 for(unsigned i=0;i<40;i++)complete_q_inflight(tickets[i]);
 assert(!g_q_nodes);
}
int main(void){
 for(unsigned i=0;i<sizeof keys;i+=32)q[pace_stripe_idx(keys+i)]=keys+i;
 for(int i=0;i<16;i++)assert(q[i]);
 for(int i=0;i<24;i++)run();
}
