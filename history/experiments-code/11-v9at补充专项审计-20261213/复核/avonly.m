#import <VideoToolbox/VideoToolbox.h>
#include <stdio.h>
#include <unistd.h>
#include <dlfcn.h>
static int ready(void){
 void *h=dlopen("/Library/GPUBundles/V9AV1/libv9av1_autoload.dylib",RTLD_NOLOAD|RTLD_LAZY);
 if(h)dlclose(h);
 return h!=NULL;
}
int main(void){@autoreleasepool{
 for(int i=0;i<4;i++){
 if(i==2) usleep(350000);
 if(i==3) usleep(650000);
 int b=ready();int ok=VTIsHardwareDecodeSupported(kCMVideoCodecType_AV1);
 printf("query=%d loader_before=%d av1=%d loader_after=%d\n",i+1,b,ok,ready());}
}}
