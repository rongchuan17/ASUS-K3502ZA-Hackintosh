#include <assert.h>
#include "queue-candidate.m"
static char q[128][64], cb[512][64];
static uint64_t seq[512];
static unsigned seed=731;
static unsigned pick(unsigned n){seed=seed*1664525u+1013904223u;return (seed>>8)%n;}
int main(){
 unsigned long long total=0,local=0;
 for(int i=0;i<60000;i++){
    unsigned k=pick(512), j=pick(128);
    switch(pick(10)){
    case 0:clear_inflight_identity(q[j],true);break;
    case 1:clear_inflight_identity(cb[k],false);seq[k]=0;break;
    case 2:if(seq[k])publish_q_inflight(seq[k]);break;
    default:if(seq[k]){complete_q_inflight(seq[k]);seq[k]=0;}
            else seq[k]=reserve_q_inflight(q[j],cb[k],1u<<(1+pick(2)),pick(5)!=0,pick(6)==0);
    }
    os_unfair_lock_lock(&g_eng_lock);
    unsigned mask=1u<<(1+pick(2));bool any=pick(4)==0,hazard=false,conflict=false,blocked=false;
    uint64_t before=g_q_gen-pick(5);
    unsigned n=0,seen=0;
    for(QueueInflightNode *p=g_q_nodes;p;p=p->next){
        total++; if(p->q!=q[j])continue;
        n++;hazard|=p->dependency_hazard||p->enqueue_pending||!p->eligible;
        if(p->ticket<before && (any || p->engine_mask!=mask))conflict=true;
    }
    for(QueueInflightNode *p=*bucket(q[j]);p;p=p->bucket_next){
        local++; if(p->q==q[j])seen++; assert(seen<=n);
    }
    assert(n==seen);
    assert(queue_conflict_state_locked(q[j],mask,any,before,&blocked)==(!hazard&&conflict));
    assert(hazard==blocked);
    os_unfair_lock_unlock(&g_eng_lock);
 }
 for(int j=0;j<128;j++)clear_inflight_identity(q[j],true);
 for(int i=0;i<64;i++)assert(!q_heads[i]);
 assert(!g_q_nodes);
 printf("60000 index comparisons, reference visits %llu bucket visits %llu, drained\n",total,local);
}
