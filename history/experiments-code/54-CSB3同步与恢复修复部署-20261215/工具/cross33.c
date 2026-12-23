#include <IOKit/IOKitLib.h>
#include <CoreFoundation/CoreFoundation.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/stat.h>
// For a future CSB2 system only. Read two matching copies of the diagnostic.
static int snapshot(io_registry_entry_t root,unsigned char *dst) {
 CFTypeRef data=IORegistryEntryCreateCFProperty(root,CFSTR("asus-cross-wait-33-v1"),kCFAllocatorDefault,0);
 if(!data)return 0;
 int ok=(CFGetTypeID(data)==CFDataGetTypeID() && CFDataGetLength(data)==2832);
 if(ok)memcpy(dst,CFDataGetBytePtr(data),2832);
 CFRelease(data);return ok;
}
int main(void) {
 umask(077);alarm(6);
 io_registry_entry_t root=IORegistryGetRootEntry(kIOMainPortDefault);
 unsigned char a[2832],b[2832];
 if(!root)return 2;
 int ok=snapshot(root,a)&&snapshot(root,b)&&!memcmp(a,b,sizeof a);
 IOObjectRelease(root);
 if(!ok){fprintf(stderr,"CSB2 snapshot not available or still changing\n");return 3;}
 FILE *f=fopen("cross33.bin","wbx");
 if(!f||fwrite(a,1,sizeof a,f)!=sizeof a||fclose(f))return 4;
 return 0;
}
