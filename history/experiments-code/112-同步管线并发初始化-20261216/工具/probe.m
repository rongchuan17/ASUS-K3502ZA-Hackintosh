#include <assert.h>
static unsigned built,active,high;
@interface DummyCompiler:NSObject
@property int mode;
@end
@implementation DummyCompiler
-(id)newLibraryWithSource:(NSString *)src options:(id)o error:(NSError**)e {
 unsigned i=__atomic_add_fetch(&built,1,__ATOMIC_RELAXED);
 unsigned a=__atomic_add_fetch(&active,1,__ATOMIC_RELAXED);
 unsigned h=__atomic_load_n(&high,__ATOMIC_RELAXED);
 while(h<a&&!__atomic_compare_exchange_n(&high,&h,a,false,__ATOMIC_RELAXED,__ATOMIC_RELAXED)){}
 @try{
  if(_mode==1&&i==1)@throw [NSException exceptionWithName:@"test" reason:@"compile" userInfo:nil];
  if(_mode==2&&i==1){usleep(80000);return nil;}
  if(_mode==3&&i==1)assert(get_or_create_sync_pipeline(self));
  if(_mode==4)return nil;
  usleep(8000);
  return [self retain];
 }@finally{__atomic_sub_fetch(&active,1,__ATOMIC_RELAXED);}
}
-(id)newFunctionWithName:(NSString*)s{return [self retain];}
-(id)newComputePipelineStateWithFunction:(id)f error:(NSError**)e{return [NSObject new];}
@end
static dispatch_semaphore_t startGate;
static unsigned readyCount;
static void *sender(void *p){@autoreleasepool{
 __atomic_add_fetch(&readyCount,1,__ATOMIC_RELEASE);
 dispatch_semaphore_wait(startGate,DISPATCH_TIME_FOREVER);
 return get_or_create_sync_pipeline((id)p);
}}
int main(){@autoreleasepool{
 startGate=dispatch_semaphore_create(0);
 for(int count=1;count<=2;count++){
  readyCount=built=high=0;
  DummyCompiler *dev[2]={[DummyCompiler new],[DummyCompiler new]};
  pthread_t t[16];void *res[16];
  for(int i=0;i<16;i++)assert(!pthread_create(t+i,NULL,sender,dev[i%count]));
  while(__atomic_load_n(&readyCount,__ATOMIC_ACQUIRE)!=16)usleep(100);
  for(int i=0;i<16;i++)dispatch_semaphore_signal(startGate);
  for(int i=0;i<16;i++){assert(!pthread_join(t[i],res+i));assert(res[i]&&res[i]==res[i%count]);}
  printf("devices %d builds %u parallel %u\n",count,built,high);
  if(count==2)assert(res[0]!=res[1]&&high>=2);
#if NEW
  assert(built==count);
#endif
 }
#if NEW
 for(int m=1;m<=4;m++){
  built=high=0;
  DummyCompiler *d=[DummyCompiler new];d.mode=m;
  if(m==1){
   @try{get_or_create_sync_pipeline(d);assert(false);}@catch(NSException *x){assert([x.name isEqual:@"test"]);}
   assert(get_or_create_sync_pipeline(d)&&built==2);
  }
  if(m==2){
   pthread_t th;void *v;
   dispatch_semaphore_signal(startGate);assert(!pthread_create(&th,NULL,sender,d));
   while(!__atomic_load_n(&active,__ATOMIC_ACQUIRE))usleep(50);
   id z=get_or_create_sync_pipeline(d);
   assert(!pthread_join(th,&v));assert(z&&z==get_or_create_sync_pipeline(d)&&built==2);
  }
  if(m==3)assert(get_or_create_sync_pipeline(d)&&built==2);
  if(m==4)assert(!get_or_create_sync_pipeline(d)&&!get_or_create_sync_pipeline(d)&&built==1);
  for(int i=0;i<8;i++)assert(!pipeBusy[i]);
  assert(!pipeDepth&&!active);
 }
#endif
 puts("PASS");return 0;
}}
