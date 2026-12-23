#include <assert.h>
#include <unistd.h>
static int queues[48],buffers[96];
typedef struct {void *q;uint64_t before;int done;} Worker;
static void *runWait(void *p){
    Worker *w=p;
    wait_queue_inflight(w->q,1<<ENGINE_CCS,false,w->before);
    __atomic_store_n(&w->done,1,__ATOMIC_RELEASE);
    return NULL;
}
static void until(int *p,int target){
    uint64_t start=uptime_ns();
    while(__atomic_load_n(p,__ATOMIC_ACQUIRE)!=target){
        assert(uptime_ns()-start<200000000ull);
        usleep(40);
    }
}
static void one(int count,int shared,int mode){
    Worker ws[48]={};pthread_t threads[48];uint64_t tickets[48]={};
    uint64_t prev=g_stat_split_timeouts;
    int n=shared?1:count;
    for(int i=0;i<n;i++){
        tickets[i]=reserve_q_inflight(queues+i,buffers+i,1<<ENGINE_RCS,true,false);
        assert(tickets[i]);
    }
    for(int i=0;i<count;i++){
        ws[i].q=queues+(shared?0:i);ws[i].before=UINT64_MAX;
        assert(!pthread_create(threads+i,NULL,runWait,ws+i));
    }
#if LANE
    int expected[SplitCount]={};
    for(int i=0;i<count;i++)++expected[split_index(ws[i].q)];
    for(int i=0;i<SplitCount;i++){
        until(&splitBuckets[i].waiters,expected[i]);
        pthread_mutex_lock(&splitBuckets[i].mtx);
        pthread_mutex_unlock(&splitBuckets[i].mtx);
    }
#else
    until(&g_split_waiters,count);
    pthread_mutex_lock(&g_split_mtx);
    pthread_mutex_unlock(&g_split_mtx);
#endif
    uint64_t begin=uptime_ns();
    int before=__atomic_load_n(&checks,__ATOMIC_RELAXED);
    for(int i=0;i<n;i++){
        uint64_t hazard=0;
        if(mode==1)clear_inflight_identity(queues+i,true);
        else if(mode==2)hazard=reserve_q_inflight(queues+i,buffers+48+i,1<<ENGINE_CCS,true,true);
        else complete_q_inflight(tickets[i]);
        until(&ws[i].done,1);
        if(mode==2){assert(hazard);complete_q_inflight(hazard);complete_q_inflight(tickets[i]);}
        for(int j=i+1;!shared && j<n;j++)assert(!__atomic_load_n(&ws[j].done,__ATOMIC_ACQUIRE));
    }
    for(int i=0;i<count;i++)assert(!pthread_join(threads[i],NULL));
    uint64_t elapsed=uptime_ns()-begin;
    assert(!g_q_nodes && prev==g_stat_split_timeouts);
#if LANE
    for(int j=0;j<SplitCount;j++){
        SplitBucket *b=&splitBuckets[j];
        assert(!b->waiters&&!b->overflow);
        for(int i=0;i<32;i++)assert(!b->lanes[i].q&&!b->lanes[i].users);
    }
#else
    assert(!g_split_waiters);
#endif
    printf("%d %d %d %d %llu\n",count,shared,mode,checks-before,elapsed);
}
#if LANE
static void coexist(void){
    SplitBucket *bucket=&splitBuckets[split_index(queues+32)];
    Worker ws[2]={};pthread_t th[2];SplitLane *held[32];
    uint64_t ticket=reserve_q_inflight(queues+32,buffers+32,1<<ENGINE_RCS,true,false);
    assert(ticket);
    pthread_mutex_lock(&bucket->mtx);
    for(int i=0;i<32;i++){held[i]=join_split_lane(bucket,queues+i);assert(held[i]);}
    pthread_mutex_unlock(&bucket->mtx);
    for(int i=0;i<2;i++){
        ws[i].q=queues+32;ws[i].before=UINT64_MAX;
        assert(!pthread_create(th+i,NULL,runWait,ws+i));
        until(&bucket->waiters,i+1);
        pthread_mutex_lock(&bucket->mtx);
        assert(bucket->overflow==1);
        if(i==0)leave_split_lane(bucket,held[0]);
        else assert(held[0]->users==1&&held[0]->q==queues+32);
        pthread_mutex_unlock(&bucket->mtx);
    }
    complete_q_inflight(ticket);
    for(int i=0;i<2;i++)assert(!pthread_join(th[i],NULL));
    pthread_mutex_lock(&bucket->mtx);
    for(int i=1;i<32;i++)leave_split_lane(bucket,held[i]);
    pthread_mutex_unlock(&bucket->mtx);
    assert(!bucket->waiters&&!bucket->overflow&&!g_q_nodes&&!g_stat_split_timeouts);
    puts("coexist PASS");
}
#endif
int main(void){
#if LANE
    coexist();
#endif
    for(int i=0;i<30;i++)one(8,0,0);
    one(8,1,0);one(40,0,0);one(8,0,1);one(8,0,2);
    uint64_t t=reserve_q_inflight(queues,buffers,1<<ENGINE_RCS,true,false);
    uint64_t start=uptime_ns();
    wait_queue_inflight(queues,1<<ENGINE_RCS,false,UINT64_MAX);
    wait_queue_inflight(queues,1<<ENGINE_CCS,false,t);
    assert(!g_stat_split_timeouts);
    wait_queue_inflight(queues,1<<ENGINE_CCS,false,UINT64_MAX);
    assert(g_stat_split_timeouts==1 && uptime_ns()-start>=250000000ull);
    complete_q_inflight(t);
    puts("PASS");
}
