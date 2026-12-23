#include "lifecycle.m"
#define N 8192
static uint64_t spans[N],cpu[8],wall_end[8];
static int ready,start_go;
typedef struct {int i,n;} Job;
static void *worker(void *arg){
 @autoreleasepool{
    Job *job=arg;int i=job->i,n=job->n;
    CPUBuffer *b=make(i*8);
    __atomic_fetch_add(&ready,1,__ATOMIC_RELEASE);
    while(!__atomic_load_n(&start_go,__ATOMIC_ACQUIRE))usleep(15);
    int64_t start=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID);
    for(int k=i;k<N;k+=n){
        uint64_t t=uptime_ns();
        mark(b,R,0,0,0);
        hook_cb_commit(b,NULL);
        assert(b->handler);
        finish(b,MTLCommandBufferStatusCompleted);
        spans[k]=uptime_ns()-t;
    }
    wall_end[i]=uptime_ns();
    cpu[i]=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID)-start;
    assert(b->nativeCount==N/n);[b release];
 }
 return NULL;
}
static int cmp(const void*a,const void*b){
 uint64_t x=*(const uint64_t*)a,y=*(const uint64_t*)b;
 return (x>y)-(x<y);
}
static void block(int n){
 assert(n==1||n==2||n==4||n==8);
 pthread_t threads[8];Job jobs[8];ready=start_go=0;
 uint64_t prior=g_stat_submit_handoffs;
 memset(g_q_profiles,0,sizeof g_q_profiles);
 for(int j=0;j<n;j++){
  jobs[j]=(Job){j,n};
  assert(!pthread_create(threads+j,NULL,worker,&jobs[j]));
 }
 while(__atomic_load_n(&ready,__ATOMIC_ACQUIRE)<n)usleep(30);
 uint64_t before=uptime_ns(),max=before,total=0;
 __atomic_store_n(&start_go,1,__ATOMIC_RELEASE);
 for(int j=0;j<n;j++){
  assert(!pthread_join(threads[j],NULL));total+=cpu[j];if(wall_end[j]>max)max=wall_end[j];
 }
 qsort(spans,N,sizeof(uint64_t),cmp);
 assert_empty();assert(!g_stat_split_timeouts&&!g_stat_mq_pace_timeouts&&!g_stat_split_waits&&!g_stat_mq_pace_waits&&!g_stat_alloc_failures);
 assert(g_stat_submit_handoffs-prior==N);
 printf("%d,%d,%d,%.5f,%.5f,%llu,%llu\n",VER,n,N,(double)(max-before)/N,(double)total/N,spans[N/2],spans[N*99/100]);
 fflush(stdout);
}
int main(void){@autoreleasepool{
 init();int n;while(scanf("%d",&n)==1)block(n);
}}
