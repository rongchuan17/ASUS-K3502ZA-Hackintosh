#include <assert.h>
static char memq[65536], cbs[64];
static uint64_t tickets[64];
static void* Q[4];
static uint64_t elapsed;
static void *waiter(void *q) {
 uint64_t start=uptime_ns();pace_multi_queue_inflight(q,3);elapsed=uptime_ns()-start;return NULL;
}
static void trial(int reload, int early) {
 memset(g_q_profiles,0,sizeof g_q_profiles);
 g_mq_pace_batch_total_min=10;g_mq_pace_timeout_ms=50;
 for(int j=0;j<10;j++)tickets[j]=reserve_q_inflight(Q[j<5?0:1],cbs+j,1<<ENGINE_RCS,true,false);
 PaceStripe *st=&g_pace_stripes[pace_stripe_idx(Q[0])];
 pthread_t t;assert(!pthread_create(&t,NULL,waiter,Q[0]));
 uint64_t start=uptime_ns();
 while(!__atomic_load_n(&st->waiters,__ATOMIC_SEQ_CST)){assert(uptime_ns()-start<200000000);usleep(50);}
 pthread_mutex_lock(&st->mtx);pthread_mutex_unlock(&st->mtx);
 if(reload)__atomic_store_n(&g_mq_pace_batch_total_min,12,__ATOMIC_RELAXED);
 if(early)pace_render_completed(cbs+5);else complete_q_inflight(tickets[5]);
 assert(!pthread_join(t,NULL));
 printf("reload %d early %d elapsed_us %llu\n",reload,early,elapsed/1000);
 for(int j=0;j<10;j++)complete_q_inflight(tickets[j]);
 assert(!g_q_nodes);
}
int main(void){
 Q[0]=memq;for(unsigned i=32;i<sizeof memq;i+=32)if(pace_stripe_idx(memq+i)!=pace_stripe_idx(Q[0])){Q[1]=memq+i;break;}
 assert(Q[1]);
 for(int k=0;k<5;k++){trial(0,0);trial(1,0);trial(1,1);}
}
