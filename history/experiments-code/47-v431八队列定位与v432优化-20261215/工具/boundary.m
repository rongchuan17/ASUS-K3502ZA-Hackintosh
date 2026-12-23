#include <assert.h>
#include <pthread.h>
#include "queue-candidate.m"
@interface BaseProbe : NSObject
- (id)probe:(id)value;
@end
@implementation BaseProbe
- (id)probe:(id)value {return value;}
@end
@interface ChildProbe : BaseProbe
@end
@implementation ChildProbe
@end
static NewTex saved;
static int probeCalls;
static id hookProbe(id obj, SEL cmd,id val){
    NewTex fn=__atomic_load_n(&saved,__ATOMIC_ACQUIRE);
    assert(fn && fn!=hookProbe);
    __atomic_fetch_add(&probeCalls,1,__ATOMIC_RELAXED);
    return fn(obj,cmd,val);
}
static void *reader(void *obj){
    @autoreleasepool {
        for (int n=0;n<10000;n++) assert([(ChildProbe*)obj probe:(id)obj]==(id)obj);
    }
    return NULL;
}
int main(void){@autoreleasepool {
    const uint64_t step=1ULL<<31;
    for(uint64_t n=0;n<100;n++){
        assert(v9mtl_epoch_for_ns(n*step)==n+1);
        assert(v9mtl_epoch_for_ns((n+1)*step-1)==n+1);
    }
    v9mtl_maybe_refresh_live_flags();
    uint64_t prev=g_live_check_epoch;
    setenv("V9CLEARFIX_DISABLE","1",1);
    v9mtl_refresh_if_newer(prev+2);
    assert(g_live_check_epoch==prev+2 && g_clearfix_live_disabled);
    unsetenv("V9CLEARFIX_DISABLE");
    v9mtl_refresh_if_newer(prev+1);
    assert(g_live_check_epoch==prev+2 && g_clearfix_live_disabled);
    v9mtl_refresh_if_newer(prev+3);
    assert(!g_clearfix_live_disabled);
    ChildProbe *obj=[ChildProbe new];
    pthread_t th[4];
    for(int i=0;i<4;i++)assert(!pthread_create(&th[i],NULL,reader,obj));
    SEL sel=@selector(probe:);
    Class c=[ChildProbe class];
    override_method(c,class_getInstanceMethod(c,sel),sel,(IMP)hookProbe,&saved);
    for(int i=0;i<4;i++)assert(!pthread_join(th[i],NULL));
    assert([obj probe:obj]==obj && probeCalls>0);
    assert(class_getMethodImplementation([BaseProbe class],sel)!=(IMP)hookProbe);
    [obj release];
    bool fb,bp;
    for(fake_sec=100;fake_sec<103;fake_sec++){
        for(int i=0;i<121;i++)assert(bcs_rate_guard_allow_tiered(false,NULL,NULL));
        for(int i=0;i<241;i++)assert(bcs_rate_guard_allow_tiered(true,&fb,&bp)&&!fb&&!bp);
    }
    assert(!bcs_rate_guard_allow_tiered(false,NULL,NULL));
    assert(bcs_rate_guard_allow_tiered(true,&fb,&bp)&&fb&&bp);
    assert(g_bcs_cooldown_until==113 && g_bcs_crit_cooldown_until==108);
    fake_sec=108;
    assert(bcs_rate_guard_allow_tiered(true,&fb,&bp)&&!fb&&bp);
    fake_sec=113;
    assert(bcs_rate_guard_allow_tiered(false,NULL,NULL));
    assert(bcs_rate_guard_allow_tiered(true,&fb,&bp)&&!fb&&!bp);
    printf("PASS epochs=100 stale=blocked callback_calls=%d critical_fallback=5s noncritical_cooldown=10s\n",probeCalls);
}}
