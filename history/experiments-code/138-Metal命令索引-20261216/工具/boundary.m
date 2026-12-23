#include <assert.h>
static char buf[64][64];
int main(){
 for(int k=0;k<512;k++){
  for(int i=0;i<33;i++){
   os_unfair_lock_lock(&g_eng_lock);
   assert(!g_cb_index_active);
   assert(!find_or_alloc_cb_locked(buf[i],NULL,false,NULL,NULL));
   assert(!g_cb_index_active);
   assert(find_or_alloc_cb_locked(buf[i],buf[i],true,NULL,NULL));
   assert(g_cb_index_active==(i==32));
   os_unfair_lock_unlock(&g_eng_lock);
  }
  for(int i=0;i<33;i++){
   CbTrackSlot out;
   assert(take_cb_snapshot((id)buf[i],&out)&&out.cb==buf[i]);
   assert(g_cb_index_active==(i!=32));
  }
  for(int i=0;i<256;i++)assert(!g_cb_index[i]);
 }
 puts("PASS 512 rounds 32/33 miss, activate, drain, rebuild");
}
