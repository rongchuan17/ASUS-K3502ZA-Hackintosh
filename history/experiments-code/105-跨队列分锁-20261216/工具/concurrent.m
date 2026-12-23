#include <assert.h>
#include <unistd.h>
typedef struct __attribute__((aligned(64))) {int q,cb;uint64_t ticket; unsigned ack;} Pair;
static Pair jobs[8];
enum {runs=1500};
static void *sender(void *a){
 Pair *p=a;
 for(unsigned i=1;i<=runs;i++){
  uint64_t t=reserve_q_inflight(&p->q,&p->cb,1<<ENGINE_RCS,true,false);assert(t);
  __atomic_store_n(&p->ticket,t,__ATOMIC_RELEASE);
  wait_queue_inflight(&p->q,1<<ENGINE_CCS,false,UINT64_MAX);
  os_unfair_lock_lock(&g_eng_lock);
  assert(!queue_conflict_locked(&p->q,1<<ENGINE_CCS,false,UINT64_MAX));
  os_unfair_lock_unlock(&g_eng_lock);
  while(__atomic_load_n(&p->ack,__ATOMIC_ACQUIRE)!=i)sched_yield();
 }
 return NULL;
}
static void *receiver(void *a){
 Pair *p=a;
 for(unsigned i=1;i<=runs;i++){
  uint64_t t;
  while(!(t=__atomic_exchange_n(&p->ticket,0,__ATOMIC_ACQ_REL)))sched_yield();
  if(!(i%13))signal_split_waiters_if_any(NULL);
  complete_q_inflight(t);
  __atomic_store_n(&p->ack,i,__ATOMIC_RELEASE);
 }
 return NULL;
}
int main(){
 pthread_t threads[16];
 uint64_t t=uptime_ns();
 for(int i=0;i<8;i++){
  assert(!pthread_create(threads+i,NULL,receiver,jobs+i));
  assert(!pthread_create(threads+i+8,NULL,sender,jobs+i));
 }
 for(int i=0;i<16;i++)assert(!pthread_join(threads[i],NULL));
 assert(!g_q_nodes&&!g_stat_split_timeouts);
 printf("12000 completed, waits %llu, us %llu PASS\n",g_stat_split_waits,(uptime_ns()-t)/1000);
}
