#include <stdio.h>
#include <dlfcn.h>
int main(void){void*h=dlopen("/System/Library/PrivateFrameworks/SkyLight.framework/SkyLight",RTLD_NOW|RTLD_LOCAL);if(!h){puts(dlerror());return 1;}const char*names[]={"SLSSetDebugOptions","CGSSetDebugOptions","SLSGetDebugOptions","CGSGetDebugOptions","SLSSetDebugOptionsData","SLSSetDebugOptionsWithData"};for(int i=0;i<6;i++){void*p=dlsym(h,names[i]);Dl_info di={0};if(p&&dladdr(p,&di))printf("%s offset=0x%lx image=%s\n",names[i],(unsigned long)((char*)p-(char*)di.dli_fbase),di.dli_fname);else printf("%s absent\n",names[i]);}return 0;}
