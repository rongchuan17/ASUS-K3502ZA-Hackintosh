#import <Foundation/Foundation.h>
#import <IOSurface/IOSurface.h>
#include "asus-gva-control.h"
// 只在这个独立进程中执行原生判定，IOSurface是CPU内存，不创建GPU对象。
int main(void){@autoreleasepool{
 asus_gva_control c={0};if(!asus_gva_locate(&c))return 1;
 unsigned char before[8],after[8];asus_gva_flags(&c,before);
 typedef unsigned char(*detach_fn)(void*,IOSurfaceRef,uint32_t);
 detach_fn detachable=(detach_fn)((char*)c.base+0x353b25);
 IOSurfaceRef surface=IOSurfaceCreate((CFDictionaryRef)@{(id)kIOSurfaceWidth:@16,(id)kIOSurfaceHeight:@16,(id)kIOSurfaceBytesPerElement:@4,(id)kIOSurfacePixelFormat:@(0x42475241U)});if(!surface)return 2;
 unsigned char layer[0x28]={0};uint32_t window_id=1;void*head=&window_id;void**headptr=&head;memcpy(layer+0x20,&headptr,sizeof(headptr));
 if(!asus_gva_disable_detachment(&c)){CFRelease(surface);return 3;}
 int result=detachable(layer,surface,0);asus_gva_flags(&c,after);int only_expected=after[0]==1&&after[5]==0;
 for(int i=0;i<8;i++)if(i!=0&&i!=5&&after[i]!=before[i])only_expected=0;
 int restored=asus_gva_restore_detachment(&c,before[0],before[5]);asus_gva_flags(&c,after);restored=restored&&!memcmp(before,after,8);CFRelease(surface);
 void*resolved=dlsym(RTLD_DEFAULT,"WSCompositorSetLayerDetachment");
 printf("{\"surface_detachable\":%d,\"only_expected_flags_changed\":%s,\"original_flags_restored\":%s,\"native_symbol_resolved\":%s,\"gpu_objects_created\":false}\n",result,only_expected?"true":"false",restored?"true":"false",resolved==(void*)c.control?"true":"false");
 return !(result==0&&only_expected&&restored);
}}
