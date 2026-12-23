#include "queue-candidate.m"
#include <assert.h>
static char keys[4096] __attribute__((aligned(4096))),buf[80];
static void *q[3]={keys,keys+64,keys+128};
static const unsigned rmask=1u<<ENGINE_RCS;
static bool wait_now(void *queue,bool inter,uint64_t now) {
   return mq_pace_should_wait_locked(queue,3,4,g_mq_pace_total_min,g_mq_pace_batch_total_min,
                                    inter,false,now,NULL
#ifdef NEW
                                    ,NULL
#endif
                                    );
}
int main(void) { @autoreleasepool{
 unsigned long cases=0,change=0,miss=0,extra=0,redundant=0;
 const unsigned floors[]={0,1,3,6,10,12,16};
 for(int i=0;i<3;i++)for(int j=0;j<i;j++)assert(pace_stripe_idx(q[i])!=pace_stripe_idx(q[j]));
 for(int a=0;a<=12;a++) for(int b=0;b<=9;b++) for(int c=0;c<=2;c++)
 for(int f=0;f<3;f++)for(int p=0;p<3;p++)for(int h=0;h<4;h++){
    int n=0,depths[]={a,b,c};
    for(int j=0;j<3;j++)for(int l=0;l<depths[j];l++)assert(reserve_q_inflight(q[j],&buf[n++],rmask,true,false));
    if(f==1){assert(reserve_q_inflight(q[2],&buf[n],rmask,true,false));pace_render_completed(&buf[n]);n++;}
    uint64_t now=uptime_ns();
    memset(g_q_profiles,0,sizeof(g_q_profiles));
    if(h){QueuePaceProfile *prof=find_or_alloc_q_profile_locked(q[h-1],now);prof->shallow_hits=6;prof->last_shallow_ns=now;}
    for(int k=0;k<7;k++)for(int t=0;t<7;t++){
       g_mq_pace_total_min=floors[k]; g_mq_pace_batch_total_min=floors[t];
       uint64_t ticket=reserve_q_inflight(q[p],&buf[n],rmask,true,false);assert(ticket);
       if(f==2)pace_render_completed(&buf[n]);
       bool before[3];for(int j=0;j<3;j++)before[j]=wait_now(q[j],true,now);
       local=broad=split=0;target=NULL;
       complete_q_inflight(ticket);cases++;
       assert(split==1);if(f==2)redundant+=!!(broad||local);
       for(int j=0;j<3;j++){
         bool needs=before[j]&&!wait_now(q[j],true,now);
         bool sent=broad||(local&&target==q[j]);
         change+=needs;miss+=needs&&!sent;extra+=sent&&!needs;
       }
    }
    for(int j=0;j<3;j++)clear_queue_inflight(q[j]);
    assert(!g_q_nodes);
 }
 printf("cases=%lu changes=%lu missed=%lu extra_targets=%lu duplicate=%lu\n",cases,change,miss,extra,redundant);
#ifdef NEW
 assert(miss==0&&redundant==0);
#else
 assert(miss>0&&redundant>0);
#endif
}}
