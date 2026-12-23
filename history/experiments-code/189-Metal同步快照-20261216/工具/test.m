#include <assert.h>
static uint8_t baseline(id cb,uint8_t target){
 CbTrackSlot t;if(!get_cb_snapshot(cb,&t))return ENGINE_NONE;
 uint8_t result=ENGINE_NONE;
 if(t.engine==ENGINE_CCS&&t.has_ccs_dirty&&target==ENGINE_RCS)result=ENGINE_CCS;
 if(t.engine==ENGINE_RCS&&t.has_rcs_write&&target==ENGINE_CCS)result=ENGINE_RCS;
 release_cb_snapshot(&t);return result;
}
int main(){@autoreleasepool{
 id cb=[NSObject new];
 CFMutableDataRef obj=CFDataCreateMutable(NULL,64);
 CFIndex original=CFGetRetainCount(obj);
 CbTrackSlot tmp;
 assert(!transition_source(cb,ENGINE_RCS,NULL)&&!transition_source(nil,ENGINE_CCS,&tmp));
 CbTrackSlot *s=find_or_alloc_cb_locked(cb,NULL,true,NULL,NULL);
 unsigned n=0;
 for(int engine=0;engine<4;engine++)
 for(int target=0;target<4;target++)
 for(int flags=0;flags<16;flags++)
 for(int count=0;count<=MAX_MANAGED_PER_CB;count++){
  s->engine=engine;s->has_ccs_dirty=!!(flags&1);s->has_rcs_write=!!(flags&2);
  s->has_private_write=!!(flags&4);s->has_overflow_managed_write=!!(flags&8);
  s->managed_count=count;
  for(int i=0;i<count;i++)s->managed_writes[i]=obj;
  uint8_t expected=baseline(cb,target);
  uint8_t actual=transition_source(cb,target,&tmp);
  assert(actual==expected);
  if(actual==ENGINE_RCS){
   assert(CFGetRetainCount(obj)==original+count);
   assert(!memcmp(s,&tmp,sizeof(tmp)));release_cb_snapshot(&tmp);
  }
  assert(transition_source(cb,ENGINE_RCS,NULL)==baseline(cb,ENGINE_RCS));
  assert(CFGetRetainCount(obj)==original);
  n++;
 }
 printf("%u decisions and ownership PASS\n",n);
 s->engine=ENGINE_RCS;
 for(int count=0;count<=16;count+=8){
  s->managed_count=count;
  for(int run=0;run<6;run++){
   uint64_t start=uptime_ns();
   for(int i=0;i<20000;i++){
    uint8_t x=run%2?transition_source(cb,ENGINE_RCS,NULL):baseline(cb,ENGINE_RCS);assert(!x);
   }
   printf("time %d %d %.2f\n",count,run%2,(uptime_ns()-start)/20000.);
  }
 }
 s->managed_count=0;CFRelease(obj);[cb release];
}}
