#include <dispatch/dispatch.h>
static dispatch_semaphore_t submitted,releaseFailure,proceeded;
static CPUBuffer *rootBuffer;
static void submitWithPause(id self,SEL cmd) {
 CPUBuffer*b=self;
 assert(t_committing_cb==(void*)b);++b->nativeCount;
 if(b==rootBuffer){
  dispatch_semaphore_signal(submitted);
  assert(!dispatch_semaphore_wait(releaseFailure,dispatch_time(DISPATCH_TIME_NOW,2*NSEC_PER_SEC)));
  b->state=MTLCommandBufferStatusError;
  @throw fault;
 }else dispatch_semaphore_signal(proceeded);
}
static void *producer(void*ptr){@autoreleasepool{
 bool raised=false;
 @try{hook_cb_commit((id)ptr,NULL);}@catch(id x){raised=x==fault;}
 assert(raised&&!t_committing_cb);
}return NULL;}
static void *consume(void*ptr){@autoreleasepool{
 hook_cb_commit((id)ptr,NULL);
}return NULL;}
static void test(int mode,int flip){
 CPUBuffer*b=make(0),*c=make(0);rootBuffer=b;
 uint8_t firstMask=flip?C:R;
 uint64_t older=mode==1?reserve_q_inflight(b->queue,&token[63],firstMask,true,false):0;
 uint64_t old=g_stat_split_timeouts;
 mark(b,firstMask,0,0,0);mark(c,flip?R:C,0,0,0);
 pthread_t u,v;
 assert(!pthread_create(&u,NULL,producer,b));
 assert(!dispatch_semaphore_wait(submitted,dispatch_time(DISPATCH_TIME_NOW,NSEC_PER_SEC)));
 assert(!pthread_create(&v,NULL,consume,c));
 uint64_t deadline=uptime_ns()+180000000;
 while(!__atomic_load_n(&g_split_waiters,__ATOMIC_SEQ_CST)){assert(uptime_ns()<deadline);usleep(25);}
 pthread_mutex_lock(&g_split_mtx);pthread_mutex_unlock(&g_split_mtx);
 uint64_t later=reserve_q_inflight(b->queue,&token[60],firstMask,true,false);
 assert(dispatch_semaphore_wait(proceeded,dispatch_time(DISPATCH_TIME_NOW,1*NSEC_PER_MSEC)));
 if(mode==2)finish(b,MTLCommandBufferStatusError);
 dispatch_semaphore_signal(releaseFailure);assert(!pthread_join(u,NULL));
 if(mode==1){
  assert(dispatch_semaphore_wait(proceeded,dispatch_time(DISPATCH_TIME_NOW,5*NSEC_PER_MSEC)));
  complete_q_inflight(older);
 }
 assert(!dispatch_semaphore_wait(proceeded,dispatch_time(DISPATCH_TIME_NOW,150*NSEC_PER_MSEC)));
 assert(!pthread_join(v,NULL));
 assert(c->nativeCount==1&&b->nativeCount==1&&old==g_stat_split_timeouts);
 if(mode!=2)finish(b,MTLCommandBufferStatusError);
 finish(c,MTLCommandBufferStatusCompleted);
 assert(g_q_nodes && g_q_nodes->ticket==later&&!g_q_nodes->next);
 complete_q_inflight(later);assert_empty();[b release];[c release];
}
int main(void){@autoreleasepool{
 init();g_orig_cb_commit=submitWithPause;
 submitted=dispatch_semaphore_create(0);releaseFailure=dispatch_semaphore_create(0);proceeded=dispatch_semaphore_create(0);
 for(int i=0;i<12;i++)for(int flip=0;flip<2;flip++)for(int mode=0;mode<3;mode++)test(mode,flip);
 assert(g_stat_split_waits==72 && g_stat_split_timeouts==0);
 printf("early_callback=24 late_callback=48 older_blocks=24 later_preserved=72 waits=72 timeouts=0 PASS\n");
 dispatch_release(submitted);dispatch_release(releaseFailure);dispatch_release(proceeded);
}}
