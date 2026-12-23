#include <assert.h>
#include <pthread.h>
#include "queue-candidate.m"
static unsigned char keys[65536];
typedef struct {void *q; int done;} Pending;
static void *sleeper(void *arg){
    Pending *p=arg;
    wait_queue_inflight(p->q,1u<<ENGINE_CCS,false,UINT64_MAX);
    __atomic_store_n(&p->done,1,__ATOMIC_RELEASE);
    return NULL;
}
static void untilWaiting(void *q,int count){
    PaceStripe *s=split_for(q);
    uint64_t end=uptime_ns()+150000000;
    while(__atomic_load_n(&s->waiters,__ATOMIC_SEQ_CST)<count){assert(uptime_ns()<end);usleep(20);}
    pthread_mutex_lock(&s->mtx);pthread_mutex_unlock(&s->mtx);
}
int main(){@autoreleasepool{
    void *a=keys,*b=NULL,*c=NULL;
    for(int i=16;i<65536;i+=16){
        if(split_for(a)==split_for(keys+i))b=keys+i;
        else c=keys+i;
    }
    assert(b&&c&&b!=c);
    for(int test=0;test<24;test++){
        Pending waiters[]={{a,0},{b,0},{c,0},{a,0}};
        uint64_t ta=reserve_q_inflight(a,&keys[1],1u<<ENGINE_RCS,true,false);
        uint64_t tb=reserve_q_inflight(b,&keys[2],1u<<ENGINE_RCS,true,false);
        uint64_t tc=reserve_q_inflight(c,&keys[3],1u<<ENGINE_RCS,true,false);
        assert(ta&&tb&&tc);
        pthread_t th[4];
        for(int i=0;i<4;i++)assert(!pthread_create(th+i,NULL,sleeper,waiters+i));
        untilWaiting(a,3);untilWaiting(c,1);
        signal_split_waiters_if_any(NULL);
        complete_q_inflight(ta);
        assert(!pthread_join(th[0],NULL)&&!pthread_join(th[3],NULL));
        assert(!__atomic_load_n(&waiters[1].done,__ATOMIC_ACQUIRE));
        assert(!__atomic_load_n(&waiters[2].done,__ATOMIC_ACQUIRE));
        if(test%2)clear_inflight_identity(b,true);
        else complete_q_inflight(tb);
        assert(!pthread_join(th[1],NULL));
        assert(!__atomic_load_n(&waiters[2].done,__ATOMIC_ACQUIRE));
        complete_q_inflight(tc);
        assert(!pthread_join(th[2],NULL));
        assert(!g_q_nodes&&!g_stat_split_timeouts);
        for(int i=0;i<V9_SPLIT_COUNT;i++)assert(g_split_stripes[i].waiters==0);
    }
    puts("PASS 24 cycles, 96 waiters, collision and global wake recheck, queue cleanup, 0 timeouts");
}}
