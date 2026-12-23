#include <assert.h>
static char keys[512][480];static volatile uintptr_t acc;
int main(){
 int sizes[]={1,4,16,64,256};
 for(int j=0;j<5;j++){
  int n=sizes[j],reps=32768/n;
  uint64_t t=uptime_ns();
  for(int r=0;r<reps;r++){
   for(int i=0;i<n;i++){
    void *p=keys[i];os_unfair_lock_lock(&g_eng_lock);
    CbTrackSlot *s=find_or_alloc_cb_locked(p,p,true,NULL,NULL);
    acc^=(uintptr_t)s;
    os_unfair_lock_unlock(&g_eng_lock);
   }
   for(int i=0;i<n;i++){
    void *p=keys[i];os_unfair_lock_lock(&g_eng_lock);
    CbTrackSlot *s=find_or_alloc_cb_locked(p,NULL,false,NULL,NULL);
    assert(s&&s->cb==p);acc^=(uintptr_t)s;
    os_unfair_lock_unlock(&g_eng_lock);
    CbTrackSlot out;assert(take_cb_snapshot((id)p,&out)&&out.cb==p);
   }
  }
  printf("%d %.2f\n",n,(uptime_ns()-t)/32768.0);
 }
}
