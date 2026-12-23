#include "queue-candidate.m"
#include <assert.h>
#include <unistd.h>
#include <stdio.h>
static char key[8192] __attribute__((aligned(4096))), cb[64];
typedef struct {void* q; uint64_t done;} Task;
static void *wait_on(void *p){ Task *t=p; pace_multi_queue_inflight(t->q,3);t->done=uptime_ns();return NULL; }
static unsigned long long max_us;
static void run(int mode,int collide,int round){
    Task tasks[4]={0};pthread_t threads[4];
    int count=mode==1||mode==2?2:4;
    void *peer=&key[3008];
    void *q[4]={0};int depth=count==4?3:4;
    assert(!g_cb_nodes&&!g_q_nodes);
    memset(g_q_profiles,0,sizeof(g_q_profiles));
    uint64_t to=g_stat_mq_pace_timeouts,nw=g_stat_mq_pace_waits;
    uint64_t ids[4]={0};
    for(int i=0;i<count;i++){
        q[i]=&key[i*(collide?512:64)];
        for(int j=0;j<i;j++)assert((pace_stripe_idx(q[i])==pace_stripe_idx(q[j]))==collide);
        for(int j=0;j<depth;j++)assert(reserve_q_inflight(q[i],cb+i*6+j,1<<ENGINE_RCS,true,false));
        tasks[i].q=q[i];
    }
    for(int j=0;j<(count==4?3:2);j++){
        ids[j]=reserve_q_inflight(peer,cb+32+j,1<<ENGINE_RCS,true,false);assert(ids[j]);
    }
    if(count==4) {
        QueuePaceProfile *p=find_or_alloc_q_profile_locked(peer,uptime_ns());
        p->last_shallow_ns=uptime_ns();p->shallow_hits=6;
    }
    if(mode==1){
        ids[3]=reserve_q_inflight(peer,cb+37,1<<ENGINE_RCS,true,false);
        assert(ids[3]);pace_render_completed(cb+37);
    }
    for(int i=0;i<count;i++)assert(!pthread_create(&threads[i],NULL,wait_on,&tasks[i]));
    uint64_t limit=uptime_ns()+100000000;
    for(int i=0;i<count;i++){
        PaceStripe *st=&g_pace_stripes[pace_stripe_idx(q[i])];
        while(__atomic_load_n(&st->waiters,__ATOMIC_SEQ_CST)<(unsigned)(collide?count:1)){assert(uptime_ns()<limit);usleep(30);}
        pthread_mutex_lock(&st->mtx);pthread_mutex_unlock(&st->mtx);
    }
    uint64_t t=uptime_ns();
    switch(mode){
      case 0:pace_multi_queue_inflight(peer,3);break;
      case 1:complete_q_inflight(ids[1]);break;
      case 2:pace_render_completed(cb+32);break;
      case 3:assert(reserve_q_inflight(peer,cb+48,1<<ENGINE_CCS,true,true));break;
      case 4:clear_queue_inflight(peer);break;
    }
    uint64_t latest=0;
    for(int i=0;i<count;i++){
        assert(!pthread_join(threads[i],NULL));
        assert(tasks[i].done>=t);
        if(tasks[i].done>latest)latest=tasks[i].done;
        clear_queue_inflight(q[i]);
    }
    assert(g_stat_mq_pace_timeouts==to && g_stat_mq_pace_waits-nw==(uint64_t)count);
    clear_queue_inflight(peer);
    assert(!g_cb_nodes&&!g_q_nodes);
    for(unsigned j=0;j<MQ_PACE_STRIPES;j++)assert(!g_pace_stripes[j].waiters);
    uint64_t us=(latest-t)/1000;
    if(us>max_us)max_us=us;
    printf("%d,%d,%d,%d,%llu\n",mode,collide,round,count,us);
}
int main(void){@autoreleasepool{
 for(int r=0;r<10;r++)for(int i=0;i<5;i++)for(int j=0;j<2;j++)run((i+r)%5,j,r);
 printf("PASS 100 rounds 320 waits max_us=%llu\n",max_us);
}}
