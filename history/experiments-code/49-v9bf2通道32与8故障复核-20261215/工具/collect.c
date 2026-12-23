#include <IOKit/IOKitLib.h>
#include <CoreFoundation/CoreFoundation.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>
int main(void) {
 umask(077);alarm(6);
 io_registry_entry_t root=IORegistryGetRootEntry(kIOMainPortDefault);
 if(!root)return 2;
 CFStringRef keys[]={CFSTR("asus-ui-timeout-v1"),CFSTR("asus-timeout-stranded-diag-v1"),CFSTR("asus-task-link-v1"),CFSTR("asus-cross-wait-v1"),CFSTR("asus-ui-timeout-v1")};
 const char *names[]={"first","stranded","task","cross","last"};
 const int lengths[]={2848,1344,12352,2832,2848};
 for(int i=0;i<5;i++){
  CFTypeRef d=IORegistryEntryCreateCFProperty(root,keys[i],kCFAllocatorDefault,0);
  if(d && CFGetTypeID(d)==CFDataGetTypeID() && CFDataGetLength(d)==lengths[i]){
   char path[64];snprintf(path,sizeof(path),"证据/%s.bin",names[i]);
   FILE *f=fopen(path,"wbx");
   if(!f||fwrite(CFDataGetBytePtr(d),1,lengths[i],f)!=lengths[i]||fclose(f))return 4;
   printf("%s %d\n",names[i],lengths[i]);
  }else fprintf(stderr,"unavailable %s\n",names[i]);
  if(d)CFRelease(d);
 }
 IOObjectRelease(root);return 0;
}
