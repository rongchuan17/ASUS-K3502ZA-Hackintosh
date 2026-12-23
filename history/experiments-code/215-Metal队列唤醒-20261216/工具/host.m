#include <assert.h>
static unsigned char qspace[131072],bufs[128];
static void *qa=qspace,*qb;
static uint64_t tickets[64];static int nt;
typedef struct {void*q;uint64_t start,end;} Worker;
static void *pace(void *arg){
 Worker *w=arg;w->start=uptime_ns();pace_multi_queue_inflight(w->q,3);w->end=uptime_ns();return NULL;
}
static void ready(int n){
 uint64_t t=uptime_ns();
 PaceStripe *st=&g_pace_stripes[pace_stripe_idx(qa)];
 while(__atomic_load_n(&st->waiters,__ATOMIC_SEQ_CST)<n){
   assert(uptime_ns()-t<200000000ull);usleep(50);
 }
 pthread_mutex_lock(&st->mtx);pthread_mutex_unlock(&st->mtx);
}
static void setup(void){
 assert(!g_q_nodes);
 memset(g_q_profiles,0,sizeof(g_q_profiles));
 for(int k=32;k<131072;k+=32)if(pace_stripe_idx(qspace+k)==pace_stripe_idx(qa)){qb=qspace+k;break;}
 assert(qb && qb!=qa);nt=0;
 for(int j=0;j<10;j++){
   tickets[nt++]=reserve_q_inflight(j<5?qa:qb,bufs+j,1<<ENGINE_RCS,true,false);
   assert(tickets[j]);
 }
 g_stat_mq_pace_backoffs=g_stat_mq_pace_timeouts=g_stat_mq_pace_waits=g_stat_mq_pace_completed_wakes=0;
}
static void clean(void){while(nt)complete_q_inflight(tickets[--nt]);}
static void run(int seed,int count,int collide){
 setup();QueuePaceProfile *pr=find_or_alloc_q_profile_locked(qa,uptime_ns());
 if(seed>=0)pr->consec_timeouts=seed;
 else {
   for(int i=0;i<7;i++)pace_multi_queue_inflight(qa,3);
   assert(pr->consec_timeouts==7&&g_stat_mq_pace_timeouts==7);
 }
 Worker workers[16]={};pthread_t threads[16];
 workers[0].q=qa;assert(!pthread_create(threads,NULL,pace,workers));ready(1);
 usleep(12000);
 for(int i=1;i<count;i++){
   workers[i].q=(collide&&i==count-1)?qb:qa;
   assert(!pthread_create(threads+i,NULL,pace,workers+i));
 }
 for(int i=0;i<count;i++)assert(!pthread_join(threads[i],NULL));
 printf("%s seed=%d n=%d collision=%d waits=%llu timeout=%llu backoff=%llu completed=%llu streak=%u",V9MTL_VERSION_STR,seed,count,collide,g_stat_mq_pace_waits,g_stat_mq_pace_timeouts,g_stat_mq_pace_backoffs,g_stat_mq_pace_completed_wakes,pr->consec_timeouts);
 for(int i=0;i<count;i++)printf(" %llu",(workers[i].end-workers[i].start)/1000);
 puts("");fflush(stdout);
 assert(g_stat_mq_pace_completed_wakes==0);
 if(collide)assert(workers[count-1].end-workers[count-1].start>=24000000);
 assert(g_stat_mq_pace_timeouts+g_stat_mq_pace_backoffs==(unsigned)(count+(seed<0?7:0)));
 clean();
}
int main(void){
 run(-1,2,0);run(0,2,0);run(7,5,1);
 for(int i=0;i<10;i++)run(7,2,0);
 return 0;
}
