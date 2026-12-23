static CPUBuffer *inside;
static int plan;
static BOOL linkWait(id self,SEL cmd){
    if(plan!=1)hook_cb_commit(self,cmd);
    if(inside)hook_cb_commit(inside,NULL);
    if(plan==2)@throw fault;
    return plan!=3;
}
static BOOL linkDeadline(id self,SEL cmd,uint64_t stamp){
    assert(stamp==37);return linkWait(self,cmd);
}
static int stateOf(CPUBuffer*b){
    for(QueueInflightNode*n=g_q_nodes;n;n=n->next)if(n->cb==b)return !!n->eligible;
    return -1;
}
static BOOL wrapper(id b,int deadline){
    return deadline?hook_cb_commitAndWaitDeadline(b,NULL,37):hook_cb_commitAndWait(b,NULL);
}
static void nested(void){
    int wrong=0,miss=0,n=0,skipped=0;
    for(int mode=0;mode<4;mode++)for(int d=0;d<2;d++)for(int same=0;same<2;same++)
    for(int ev=0;ev<2;ev++)for(int ex=0;ex<2;ex++)for(int i=0;i<2;i++){
        plan=mode;
        CPUBuffer*b=make(0);inside=make(same?0:1);
        b->wake=inside->wake=0;mark(b,i?R:C,ex,ev,0);mark(inside,i?C:R,ex,ev,0);
        BOOL result=NO,caught=NO;
        @try {result=wrapper(b,d);}@catch(id e){assert(e==fault);caught=YES;}
        assert(caught==(mode==2)&&result==(mode<2)&&!t_committing_cb&&!t_deferred_submit);
        assert(inside->nativeCount==1&&b->nativeCount==(mode!=1));
        if(stateOf(inside)==1)wrong++;
        if(mode==0&&stateOf(b)!=1)miss++;
        if(mode==0&&!same&&!ev){
            os_unfair_lock_lock(&g_eng_lock);
            bool waits=queue_conflict_locked(b->queue,i?C:R,false,UINT64_MAX);
            os_unfair_lock_unlock(&g_eng_lock);
            if(!waits)skipped++;
        }
        if(mode==1)take_cb_snapshot(b,NULL);
        else finish(b,MTLCommandBufferStatusCompleted);
        finish(inside,MTLCommandBufferStatusError);
        assert_empty();[b release];[inside release];inside=nil;n++;
    }
    printf("nested=%d wrong_receiver=%d unacknowledged=%d missed_conflict=%d\n",n,wrong,miss,skipped);
    if(VER>=427)assert(!wrong&&!miss&&!skipped);else assert(wrong==64&&miss==32&&skipped==8);
}
@interface BrokenGetter:CPUBuffer
@end
@implementation BrokenGetter
-(MTLCommandBufferStatus)status{@throw @"getter threw";}
@end
static void failed(void){
    int n=0,leak=0,preserved=0;
    for(int path=0;path<5;path++)for(int s=0;s<7;s++)for(int mask=0;mask<2;mask++){
        CPUBuffer*b=s==6?[BrokenGetter new]:make(0);b->queue=&token[0];
        b->wake=path==0;b->mode=path==0?2:0;
        b->state=(MTLCommandBufferStatus)s;
        mark(b,mask?C:R,0,0,0);
        plan=path<=2?2:3;
        BOOL caught=NO;
        @try {if(path==0)hook_cb_commit(b,NULL);else assert(!wrapper(b,path%2));}
        @catch(id e){assert(e==fault);caught=YES;}
        assert(caught==(path<=2)&&b->nativeCount==1&&b->handler&&!t_deferred_submit&&!t_committing_cb);
        if(s==MTLCommandBufferStatusError){
            leak+=stateOf(b)!=-1;
        }else{assert(stateOf(b)!=-1);preserved++;}
        uint64_t peer=reserve_q_inflight(b->queue,&token[88],R,true,false);
        finish(b,MTLCommandBufferStatusError);
        assert(g_q_nodes&&g_q_nodes->ticket==peer&&!g_q_nodes->next);
        complete_q_inflight(peer);assert_empty();[b release];n++;
    }
    printf("error_cases=%d terminal_stale=%d preserved=%d\n",n,leak,preserved);
    assert(leak==(VER>=427?0:10)&&preserved==60);
}
static void delayed(void){
 for(int i=0;i<2;i++){
    CPUBuffer*b=make(0),*c=make(0);b->mode=2;b->state=MTLCommandBufferStatusError;
    mark(b,i?R:C,0,0,0);
    @try{hook_cb_commit(b,NULL);assert(false);}@catch(id e){assert(e==fault);}
    mark(c,i?C:R,0,0,0);
    uint64_t prev=g_stat_split_timeouts, start=uptime_ns();
    hook_cb_commit(c,NULL);
    uint64_t elapsed=uptime_ns()-start;
    assert(g_stat_split_timeouts-prev==(VER>=427?0:1));assert(c->nativeCount==1);
    printf("elapsed_ns=%llu timeout=%llu\n",elapsed,g_stat_split_timeouts-prev);
    finish(b,MTLCommandBufferStatusError);assert(stateOf(c)==1);
    finish(c,MTLCommandBufferStatusCompleted);assert_empty();[b release];[c release];
 }
}
int main(void){@autoreleasepool{
 init();g_orig_cb_commitAndWait=linkWait;g_orig_cb_commitAndWaitDeadline=linkDeadline;
 nested();failed();delayed();puts("PASS");
}}
