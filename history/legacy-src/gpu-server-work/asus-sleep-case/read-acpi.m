#import <Foundation/Foundation.h>
#import <IOKit/IOKitLib.h>
int main(int argc, const char **argv) {
 @autoreleasepool {
  if(argc!=2)return 2;
  io_service_t expert=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceMatching("AppleACPIPlatformExpert"));
  if(!expert){fprintf(stderr,"ACPI platform service absent\n");return 3;}
  CFTypeRef prop=IORegistryEntryCreateCFProperty(expert,CFSTR("ACPI Tables"),kCFAllocatorDefault,0);IOObjectRelease(expert);
  if(!prop){fprintf(stderr,"ACPI Tables property unavailable through direct API\n");return 4;}
  id obj=CFBridgingRelease(prop);
  if(![obj isKindOfClass:[NSDictionary class]]){fprintf(stderr,"ACPI Tables unexpected type\n");return 5;}
  NSString *dir=[NSString stringWithUTF8String:argv[1]];NSError *err=nil;
  if(![[NSFileManager defaultManager]createDirectoryAtPath:dir withIntermediateDirectories:YES attributes:nil error:&err])return 6;
  for(NSString *name in obj){id data=obj[name];if(![data isKindOfClass:[NSData class]])continue;
   if([name rangeOfString:@"/"].location!=NSNotFound)continue;
   NSString *path=[dir stringByAppendingPathComponent:[name stringByAppendingString:@".aml"]];
   if(![data writeToFile:path options:NSDataWritingAtomic error:&err])return 7;
   printf("%s %lu bytes\n",name.UTF8String,(unsigned long)[data length]);
  }
 }
 return 0;
}
