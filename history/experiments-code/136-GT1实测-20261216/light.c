#include <IOKit/IOKitLib.h>
#include <mach/mach_time.h>
#include <stdio.h>
#include <unistd.h>
int main(){
 io_service_t dev=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceMatching("IntelAccelerator"));
 if(!dev)return 1;
 CFStringRef keys[]={CFSTR("xe-q2-trace"),CFSTR("xe-q3-trace"),CFSTR("xe-q4-trace"),CFSTR("xe-q5-trace"),CFSTR("xe-gt1-trace")};
 int sizes[]={517,1032,642,2051,261};
 for(int i=0;i<12;i++){
  uint64_t t=mach_absolute_time(); fwrite(&t,8,1,stdout);
  for(int k=0;k<5;k++){
   CFDataRef data=IORegistryEntryCreateCFProperty(dev,keys[k],0,0);
   if(!data||CFGetTypeID(data)!=CFDataGetTypeID()||CFDataGetLength(data)!=8*sizes[k])return 2;
   fwrite(CFDataGetBytePtr(data),8,sizes[k],stdout);CFRelease(data);
  }
  t=mach_absolute_time();fwrite(&t,8,1,stdout);fflush(stdout);usleep(1050000);
 }
 IOObjectRelease(dev);
}
