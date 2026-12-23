#include <assert.h>
static char keys[65536],bufs[128];
static void* q[16];
static uint64_t tickets[128];
static unsigned seed=112345;
static unsigned nextbit(void){seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;return seed;}
static void reg(unsigned i,unsigned a,unsigned b){
 PaceStripe *s=g_pace_stripes+i;
 pthread_mutex_lock(&s->mtx);pace_enter(s,i,a,b);pthread_mutex_unlock(&s->mtx);
}
static void unreg(unsigned i){
 PaceStripe *s=g_pace_stripes+i;
 pthread_mutex_lock(&s->mtx);pace_leave(s,i);pthread_mutex_unlock(&s->mtx);
}
int main(void){
 for(unsigned i=0;i<sizeof keys;i+=32)q[pace_stripe_idx(keys+i)]=keys+i;
 for(int i=0;i<16;i++)assert(q[i]);
 unsigned long actual=0,all=0;
 for(unsigned j=0;j<32768;j++){
  unsigned a[16],b[16];unsigned live=nextbit()&65535;
  for(unsigned i=0;i<16;i++)if(live>>i&1){
    a[i]=nextbit()%33;b[i]=nextbit()%33;
    reg(i,a[i],b[i]);
  }
  unsigned n=1+nextbit()%80, own=nextbit()%16, other=nextbit()%16;
  unsigned active[16]={0},total=0;
  for(unsigned k=0;k<n;k++){
    unsigned ix=k==0?own:(j%3==0?other:nextbit()%16);
    tickets[k]=reserve_q_inflight(q[ix],bufs+k,1<<ENGINE_RCS,true,false);
    assert(tickets[k]);
    if(k && !(nextbit()%5))g_q_nodes->pace_finished=1;
    else {active[ix]++;total++;}
  }
  seen=0;
  if(j&1)pace_render_completed(bufs);else complete_q_inflight(tickets[0]);
  assert(!(seen&~live));
  for(unsigned i=0;i<16;i++)if(live>>i&1){
    unsigned before=active[i],after=before-(i==own);
    unsigned f[2]={a[i],b[i]};
    for(int x=0;x<2;x++)for(unsigned lim=1;lim<=8;lim++){
      int was=before>=lim&&total>before&&total>=f[x];
      int now=after>=lim&&total-1>after&&total-1>=f[x];
      if(was&&!now)assert(seen>>i&1);
    }
    unreg(i);
  }
  actual+=__builtin_popcount(seen);all+=__builtin_popcount(live);
  assert(!pace_active_stripes);
  for(unsigned i=0;i<n;i++)complete_q_inflight(tickets[i]);
  assert(!g_q_nodes);
 }
 for(unsigned k=1;k<=32;k++){
  reg(1,k,0);reg(1,0,32);unreg(1);seen=0;
  pace_depth_drop(q[2],q[3],true,k-1);assert(seen==2);unreg(1);
  assert(!g_pace_stripes[1].watched_depths&&!pace_active_stripes);
 }
 for(unsigned i=0;i<16;i++)reg(i,0,10);
 for(unsigned i=0;i<16;i++)tickets[i]=reserve_q_inflight(q[i],bufs+i,1<<ENGINE_RCS,true,false);
 seen=0;pace_render_completed(bufs);assert(seen==1);
 seen=0;complete_q_inflight(tickets[0]);assert(!seen);
 tickets[16]=reserve_q_inflight(q[0],bufs+16,1<<ENGINE_CCS,true,true);
 seen=0;complete_q_inflight(tickets[16]);assert(seen==65535);
 for(unsigned i=0;i<16;i++){unreg(i);complete_q_inflight(tickets[i]);}
 assert(!g_q_nodes&&!pace_active_stripes);
 printf("PASS 32768 depth transitions, 32 colliding floors, early completion and hazard. Notified %lu of %lu active stripes (both completion paths combined).\n",actual,all);
}
