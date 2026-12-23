#include <assert.h>
#include <pthread.h>
static char keys[65536][32];
static void exercise(void **arr,int len,int rounds){
 for(int round=0;round<rounds;round++){
  for(int i=0;i<len;i++){
   void* p=arr[i];
   os_unfair_lock_lock(&g_eng_lock);
   assert(!find_or_alloc_cb_locked(p,NULL,false,NULL,NULL));
   CbTrackSlot *s=find_or_alloc_cb_locked(p,p,true,NULL,NULL);
   assert(s&&s->cb==p&&s->q==p);
   assert(find_or_alloc_cb_locked(p,NULL,true,NULL,NULL)==s);
   os_unfair_lock_unlock(&g_eng_lock);
  }
  for(int i=0;i<len;i++){
   void *p=arr[(i*37+round)%len]; CbTrackSlot out={};
   if(i&1){assert(take_cb_snapshot((id)p,&out));assert(out.cb==p&&out.q==p);}
   else finish_cb_unlink_and_check_conflict((id)p,p,0,false,false,0,NULL,NULL);
   assert(!take_cb_snapshot((id)p,&out));
  }
 }
}
static void *worker(void *p){
 void *v[64];
 for(int j=0;j<64;j++)v[j]=keys[(uintptr_t)p*64+j];
 exercise(v,64,100);return NULL;
}
int main(){
 void *arr[128];int n=0;
 for(unsigned i=0;i<65536&&n<128;i++)if(cb_bucket(keys[i])==0)arr[n++]=keys[i];
 assert(n==128);exercise(arr,128,32);
 pthread_t th[8];
 for(uintptr_t i=0;i<8;i++)assert(!pthread_create(&th[i],NULL,worker,(void*)i));
 for(int i=0;i<8;i++)pthread_join(th[i],NULL);
 assert(!g_cb_nodes&&g_cb_free_n==64&&!g_cb_index_active);
 for(int j=0;j<256;j++)assert(!g_cb_index[j]);
 puts("PASS 4096 collision cycles 51200 threaded cycles 2 removal paths");
}
