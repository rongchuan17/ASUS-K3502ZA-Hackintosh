#import <IOKit/IOKitLib.h>
static void snapshot(int phase){
 auto parent=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceNameMatching("IntelAccelerator"));
 if(!parent)parent=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceMatching("IntelAccelerator"));
 io_iterator_t it=0;
 if(!parent||IORegistryEntryGetChildIterator(parent,kIOServicePlane,&it)!=0)abort();
 IOObjectRelease(parent);
 io_registry_entry_t e;
 NSString *prefix=[NSString stringWithFormat:@"pid %d, ",getpid()];
 while((e=IOIteratorNext(it))){
  if(IOObjectConformsTo(e,"IGAccelCommandQueue")){
   CFMutableDictionaryRef d=NULL;
   if(!IORegistryEntryCreateCFProperties(e,&d,kCFAllocatorDefault,0)&&d){
    NSDictionary *a=CFBridgingRelease(d);
    if([a[@"IOUserClientCreator"] hasPrefix:prefix]){
     uint64_t ident=0;IORegistryEntryGetRegistryEntryID(e,&ident);
     fprintf(stderr,"SNAP %d %llu %llu %llu\n",phase,ident,[a[@"lastSubmittedTime"] unsignedLongLongValue],[a[@"accumulatedGPUTime"] unsignedLongLongValue]);
    }
   }
  }
  IOObjectRelease(e);
 }
 IOObjectRelease(it);
}
