#include <IOKit/IOKitLib.h>
#include <CoreFoundation/CoreFoundation.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/stat.h>
#include <stdint.h>
// Single snapshot. No registry enumeration, matching, writes or polling.
int main(void){
    umask(077);alarm(6);
    io_registry_entry_t root=IORegistryGetRootEntry(kIOMainPortDefault);
    if (!root) return 2;
    CFStringRef keys[]={CFSTR("asus-wake-epoch-v1"),CFSTR("asus-ui-timeout-v1"),
       CFSTR("asus-bcs-recent-v1"),CFSTR("asus-bcs-recent-batch-v1"),
       CFSTR("asus-gpu-reset-v1"),CFSTR("asus-bcs-wake-source-v1"),
       CFSTR("asus-ccs-orphan-state"),CFSTR("asus-cross-wait-v1"),CFSTR("asus-wake-epoch-v1")};
    const char *names[]={"start","timeout","recent","batch","reset","trace","orphan","cross","end"};
    const int sizes[]={4456,2848,40992,22064,3104,163872,328,2832,4456};
    unsigned bad=0;
    for(int i=0;i<9;i++){
        CFTypeRef data=IORegistryEntryCreateCFProperty(root,keys[i],kCFAllocatorDefault,0);
        if(data && CFGetTypeID(data)==CFDataGetTypeID() && CFDataGetLength(data)==sizes[i]){
            char file[64];snprintf(file,sizeof(file),"%s.bin",names[i]);FILE *o=fopen(file,"wbx");
            size_t len=(size_t)sizes[i];
            if(!o || fwrite(CFDataGetBytePtr(data),1,len,o)!=len || fclose(o))return 3;
            printf("%s %d\n",file,sizes[i]);
        }else if(i!=7){fprintf(stderr,"missing or version mismatch %s\n",names[i]);bad++;}
        if(data)CFRelease(data);
    }
    IOObjectRelease(root);return bad?4:0;
}
