static unsigned notified;
static void *opposite(void *opaque) {
 wait_queue_inflight(opaque,1<<ENGINE_CCS,false,UINT64_MAX);
 __atomic_store_n(&notified,1,__ATOMIC_RELEASE);
 return NULL;
}
static void cross(int event) {
 setup();
 QueuePaceProfile *prof=find_or_alloc_q_profile_locked(qa,uptime_ns());
 prof->consec_timeouts=7;notified=0;
 pthread_t slow;
 uint64_t start=uptime_ns();
 assert(!pthread_create(&slow,NULL,opposite,qa));
 while(!__atomic_load_n(&g_split_waiters,__ATOMIC_SEQ_CST)){
  assert(uptime_ns()-start<200000000ull);usleep(50);
 }
 pthread_mutex_lock(&g_split_mtx);pthread_mutex_unlock(&g_split_mtx);
 pace_multi_queue_inflight(qa,3);
 assert(g_stat_mq_pace_timeouts==1);
 uint64_t deadline=prof->backoff_until_ns;
 assert(deadline);
 pace_multi_queue_inflight(qa,3);
 assert(g_stat_mq_pace_backoffs==1 && prof->backoff_until_ns==deadline);
 assert(!__atomic_load_n(&notified,__ATOMIC_ACQUIRE));
 assert(queue_conflict_locked(qa,1<<ENGINE_CCS,false,UINT64_MAX));
 if(event){
  uint64_t hazard=reserve_q_inflight(qa,bufs+30,1<<ENGINE_CCS,true,true);
  assert(hazard);assert(!pthread_join(slow,NULL));complete_q_inflight(hazard);
 }else{
  for(int j=0;j<4;j++)complete_q_inflight(tickets[j]);
  assert(!__atomic_load_n(&notified,__ATOMIC_ACQUIRE));
  complete_q_inflight(tickets[4]);assert(!pthread_join(slow,NULL));
 }
 assert(notified && !g_stat_split_timeouts && !g_split_waiters);
 clean();
}
static void timed_out(void){
 setup();
 QueuePaceProfile *p=find_or_alloc_q_profile_locked(qa,uptime_ns());
 p->backoff_until_ns=uptime_ns()-1;
 pace_multi_queue_inflight(qa,3);
 assert(!g_stat_mq_pace_backoffs && g_stat_mq_pace_timeouts==1);
 clean();
}
int main(void){
 for(int i=0;i<8;i++)cross(i%2);
 timed_out();puts("PASS live split wait, all completions, explicit event hazard, expired backoff");
}
