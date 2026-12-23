#include <IOKit/IOKitLib.h>
#include <CoreFoundation/CoreFoundation.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/stat.h>
#include <stdint.h>
int main(void) {
    umask(077);
    alarm(6);
    io_registry_entry_t root = IORegistryGetRootEntry(kIOMainPortDefault);
    if (!root) return 2;
    CFStringRef keys[] = {CFSTR("asus-gpu-reset-v1"),CFSTR("asus-ui-timeout-v1"),CFSTR("asus-bcs-wake-source-v1")};
    const char *file[] = {"reset.bin","timeout.bin","trace.bin"};
    int errors=0;
    for (int i=0;i<3;i++) {
        CFTypeRef v=IORegistryEntryCreateCFProperty(root,keys[i],kCFAllocatorDefault,0);
        if (!v || CFGetTypeID(v)!=CFDataGetTypeID()) {
            fprintf(stderr,"unavailable %s\n",file[i]);errors++;
        } else {
            long n=CFDataGetLength(v);
            if (n<32 || n>200000) return 3;
            FILE *out=fopen(file[i],"wbx");
            if(!out || fwrite(CFDataGetBytePtr(v),1,n,out)!= (size_t)n || fclose(out)) return 4;
            printf("%s %ld\n",file[i],n);
        }
        if(v)CFRelease(v);
    }
    IOObjectRelease(root);
    return errors ? 5:0;
}
