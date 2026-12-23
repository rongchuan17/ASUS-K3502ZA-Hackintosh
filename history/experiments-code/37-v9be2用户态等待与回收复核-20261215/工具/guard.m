static void followup(void){
    CPUBuffer *b=make(0),*c=make(0);b->mode=1;
    for(unsigned i=0;i<5;i++){
        mark(b,R,false,false,false);
        bool failed=false;
        @try{hook_cb_commit(b,NULL);}@catch(id ex){failed=ex==fault;}
        assert(failed&&!b->nativeCount);
        uint64_t count=g_stat_split_timeouts;
        mark(c,C,false,false,false);
        uint64_t now=uptime_ns();hook_cb_commit(c,NULL);
        uint64_t ns=uptime_ns()-now;
        assert(c->handler&&c->nativeCount==(int)i+1);
        uint64_t timeouts=g_stat_split_timeouts-count;
        printf("fault,%u,%llu,%llu\n",i,ns,timeouts);
#if VER>=425
        assert(!timeouts);
#else
        assert(timeouts==1 && ns>=SPLIT_WAIT_TIMEOUT_NS);
#endif
        finish(c,MTLCommandBufferStatusCompleted);
        take_cb_snapshot(b,NULL);clear_inflight_identity(b,false);assert_empty();
    }
    [b release];[c release];
}
#if VER==426
static void plain(void){
    CPUBuffer*b=make(0),*other=make(0);
    int cases=0,accepted=0;
    for(unsigned flags=0;flags<1024;flags++)for(unsigned mask=0;mask<8;mask++)for(int peer=0;peer<9;peer++){
        mark(b,mask,flags&1,flags&2,flags&4);
        CbTrackSlot*s=&g_cb_nodes->state;
        s->has_rcs_write=!!(flags&8);s->has_ccs_dirty=!!(flags&16);
        s->needs_split_wait=!!(flags&32);s->has_tail_bcs_sync=!!(flags&64);
        s->has_overflow_managed_write=!!(flags&128);
        if(flags&256)s->enqueue_order=31;
        if(flags&512)s->engine=ENGINE_CCS;
        if(peer==1||peer==2)mark(other,C,true,peer==2,false);
        uint64_t idn=0;
        if(peer>=3)idn=reserve_q_inflight(peer==8?&token[80]:other->queue,other,peer==4?R:C,peer!=5,peer==6||peer==8);
        if(peer==7)g_q_nodes->enqueue_pending=1;
        CbTrackSlot got={0},snap=*s;
        bool fast=plain_render_snapshot(b,&got);
        if(fast){
            assert(!memcmp(&snap,&got,sizeof(snap)));
            assert(mask==R && !(flags&~8u) && (peer==0||peer==3||peer==4||peer==8));
            void*q=b->queue;id cb=b;
            ORIGINAL_PREDICATE
            assert(!dependent);
            release_cb_snapshot(&got);accepted++;
        }
        if(mask==R&&!(flags&~8u)&&(peer==0||peer==3||peer==4||peer==8))assert(fast);
        if(idn)complete_q_inflight(idn);
        take_cb_snapshot(b,NULL);take_cb_snapshot(other,NULL);assert_empty();cases++;
    }
    printf("plain_predicate,%d,%d\n",cases,accepted);
    assert(cases==73728&&accepted==8);
    [b release];[other release];
}
#endif
int main(void){@autoreleasepool{
 init();followup();
#if VER==426
 plain();
#endif
}}
