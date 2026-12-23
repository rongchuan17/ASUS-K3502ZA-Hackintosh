static void matrix(void){
 int cases=0,retired=0,expected=0,unsafe=0,miss=0;
 for(int path=0;path<5;path++)for(int init=0;init<=6;init++)for(int end=0;end<=5;end++)
 for(int mask=0;mask<2;mask++)for(int ev=0;ev<2;ev++)for(int ex=0;ex<2;ex++){
  CPUBuffer*b=init==6?[BrokenGetter new]:make(0);
  b->queue=&token[0];b->wake=path==0;b->mode=path==0?2:0;
  b->state=(MTLCommandBufferStatus)init;transition=end;
  mark(b,mask?C:R,ex,ev,0);plan=path<=2?2:3;
  BOOL caught=NO;
  @try{if(path==0)hook_cb_commit(b,NULL);else assert(!wrapper(b,path%2));}
  @catch(id x){assert(x==fault);caught=YES;}
  assert(caught==(path<=2)&&!t_deferred_submit&&!t_committing_cb&&b->nativeCount==1);
  bool want=(init==0||init==1)&&end==MTLCommandBufferStatusError;
  bool actual=stateOf(b)==-1;
  retired+=actual;expected+=want;unsafe+=actual&&!want;miss+=!actual&&want;
  uint64_t peer=reserve_q_inflight(b->queue,&token[83],C,true,false);
  finish(b,MTLCommandBufferStatusError);
  assert(g_q_nodes&&g_q_nodes->ticket==peer&&!g_q_nodes->next);
  complete_q_inflight(peer);assert_empty();[b release];cases++;
 }
 printf("matrix=%d expected=%d removed=%d extra=%d missing=%d\n",cases,expected,retired,unsafe,miss);
 assert(cases==1680&&expected==80);
 if(VER==428)assert(!unsafe&&!miss);
 if(VER==427)assert(unsafe==160&&!miss);
 if(VER<427)assert(!unsafe&&miss==80);
 transition=-1;
}
