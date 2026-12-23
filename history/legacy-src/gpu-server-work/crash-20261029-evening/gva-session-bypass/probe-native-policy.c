#include <stdio.h>
#include "asus-gva-control.h"
// 测试仅修改这个新建进程自己的布尔状态，不触碰WindowServer，不创建GPU对象。
int main(void){
 asus_gva_control c={0};if(!asus_gva_locate(&c)){puts("signature mismatch");return 1;}
 typedef unsigned char(*predicate_fn)(void*,uint32_t,unsigned char,double,double,double,double);
 predicate_fn predicate=(predicate_fn)((char*)c.base+0x354179);unsigned char fake[0x90]={0},before[8],after[8];asus_gva_flags(&c,before);int old=before[5];
 if(old>1)return 2;
 if(!asus_gva_set(&c,0))return 3;
 int normal_nv12=predicate(fake,0x4e563132U,0,1920,1080,2880,1620),normal_bgra=predicate(fake,0x42475241U,0,1920,1080,2880,1620);
 if(!asus_gva_set(&c,1))return 4;
 int bypass_nv12=predicate(fake,0x4e563132U,0,1920,1080,2880,1620),bypass_bgra=predicate(fake,0x42475241U,0,1920,1080,2880,1620);
 if(!asus_gva_set(&c,old))return 5;asus_gva_flags(&c,after);
 printf("{\"normal_nv12\":%d,\"normal_bgra\":%d,\"bypass_nv12\":%d,\"bypass_bgra\":%d,\"original_flags_restored\":%s,\"gpu_objects_created\":false}\n",normal_nv12,normal_bgra,bypass_nv12,bypass_bgra,!memcmp(before,after,8)?"true":"false");
 return !(normal_nv12==0&&normal_bgra==1&&bypass_nv12==1&&bypass_bgra==1&&!memcmp(before,after,8));
}
