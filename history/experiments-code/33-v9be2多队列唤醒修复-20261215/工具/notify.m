#include "queue-candidate.m"
#include <assert.h>
#include <stdio.h>
#include <unistd.h>
static char buf[256], keys[8192] __attribute__((aligned(4096)));
static void *q=&keys[0],*peer=&keys[64],*collision=&keys[512];
static const uint8_t rm=1u<<ENGINE_RCS,cm=1u<<ENGINE_CCS;
static uint64_t setup(void *queue,int offset,int count){
    uint64_t t=0;
    for(int i=0;i<count;i++){t=reserve_q_inflight(queue,&buf[offset+i],rm,true,false);assert(t);}
    return t;
}
static void *waiting(void *arg){pace_multi_queue_inflight(arg,3);return NULL;}
static void shallow(void *queue,uint64_t now){
    QueuePaceProfile *p=find_or_alloc_q_profile_locked(queue,now);
    p->last_shallow_ns=now;p->shallow_hits=6;
}
static void arm(void *queue,pthread_t *thread){
    PaceStripe *st=&g_pace_stripes[pace_stripe_idx(queue)];
    assert(!pthread_create(thread,NULL,waiting,queue));
    uint64_t end=uptime_ns()+200000000;
    while(!__atomic_load_n(&st->waiters,__ATOMIC_SEQ_CST)) {assert(uptime_ns()<end); usleep(25);}
    pthread_mutex_lock(&st->mtx);pthread_mutex_unlock(&st->mtx);
}
static void run(int mode,int iteration){
#ifdef LEGACY
    if(mode==0||mode==7)return;
#endif
    assert(!g_q_nodes&&!g_cb_nodes);
    memset(g_q_profiles,0,sizeof(g_q_profiles));
    void *p=mode==4?collision:peer;
    int a=5,b=5;
    if(mode==1||mode==4){a=10;b=1;}
    if(mode==2||mode==3||mode==6){a=3;b=3;}
    if(mode==5||mode==7){a=6;b=5;}
    setup(q,0,a);
    uint64_t victim=setup(p,30,b);
    uint64_t now=uptime_ns(),early=0;
#ifndef LEGACY
    if(mode==0||mode==7) {
        early=setup(q,64,1);pace_render_completed(&buf[64]);
        assert(g_q_nodes->pace_finished&&g_q_nodes->ticket==early);
    }
#endif
    if(mode==2||mode==3||mode==6)shallow(p,now-1000000ull);
    if(mode==3){
        for(unsigned i=0;i<MQ_Q_PROFILE_SLOTS-2;i++)
            find_or_alloc_q_profile_locked(&keys[1024+32*i],now);
    }
    uint64_t prev=g_stat_mq_pace_timeouts,before=g_stat_mq_pace_waits;
    pthread_t thread;
    arm(q,&thread);
    uint64_t t=uptime_ns();
    switch(mode){
        case 2:pace_multi_queue_inflight(p,3);break;
        case 3:pace_multi_queue_inflight(&keys[4096],3);break;
        case 6:assert(reserve_q_inflight(p,&buf[83],cm,true,true));break;
        case 7:complete_q_inflight(early);break;
        default:complete_q_inflight(victim);break;
    }
    assert(!pthread_join(thread,NULL));
    double ms=(uptime_ns()-t)*1e-6;
    assert(g_stat_mq_pace_waits-before==1);
    uint64_t tmos=g_stat_mq_pace_timeouts-prev;
    assert(tmos==(mode==5||mode==7));
    if(mode==0)assert(queue_conflict_locked(q,cm,false,UINT64_MAX));
    printf("%d,%d,%.6f,%llu\n",mode,iteration,ms,tmos);
    clear_queue_inflight(q);clear_queue_inflight(p);
    assert(!g_q_nodes&&!g_cb_nodes);
    for(unsigned i=0;i<MQ_PACE_STRIPES;i++)assert(!g_pace_stripes[i].waiters);
}
int main(void){@autoreleasepool{
 assert(pace_stripe_idx(q)!=pace_stripe_idx(peer));
 assert(pace_stripe_idx(q)==pace_stripe_idx(collision));
 for(int i=0;i<12;i++)for(int m=0;m<8;m++)run((m+i)%8,i);
}}
