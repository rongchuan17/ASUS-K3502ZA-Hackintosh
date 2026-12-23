#include "queue-candidate.m"
#include <assert.h>
#include <stdio.h>
static unsigned char tokens[2880],qs[512] __attribute__((aligned(512)));
static uint64_t ids[2880];
int main(void){@autoreleasepool{
  unsigned variant, rounds=0;
  while(scanf("%u",&variant)==1) {
    assert(!g_q_nodes&&variant<=1);
    broad=local=split=0;
    unsigned active=0,peak=0;
    for(unsigned j=0;j<5760;j++){
      unsigned op,queue,i;
      assert(scanf("%u%u%u",&op,&queue,&i)==3&&queue<4&&i<2880);
      if(op==1){
        assert(!ids[i]);
        ids[i]=reserve_q_inflight(&qs[queue*64],&tokens[i],1u<<ENGINE_RCS,true,false);
        assert(ids[i]);active++;if(active>peak)peak=active;
      } else {
        assert(ids[i]&&active);
        if(variant)pace_render_completed(&tokens[i]);
        complete_q_inflight(ids[i]);ids[i]=0;active--;
      }
    }
    assert(!active&&!g_q_nodes&&split==5760);
    printf("%u,%u,%u,%lu,%lu,%lu\n",rounds++,variant,peak,broad,local,split);
  }
}}
