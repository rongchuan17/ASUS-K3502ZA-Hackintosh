#import <Foundation/Foundation.h>
#import <mach/mach_time.h>
#include <unistd.h>
extern NSDictionary *IOReportCopyChannelsInGroup(NSString*,NSString*,uint64_t,uint64_t,uint64_t);
extern void *IOReportCreateSubscription(void*,NSDictionary*,NSDictionary**,uint64_t,id);
extern NSDictionary *IOReportCreateSamples(void*,NSDictionary*,id);
extern NSString *IOReportChannelGetChannelName(NSDictionary*);
extern int64_t IOReportSimpleGetIntegerValue(NSDictionary*,int);
int main(int argc,char **argv){@autoreleasepool{
 NSString *group=argc>1?@(argv[1]):@"pmtelemetry_cpu";
 NSDictionary *list=IOReportCopyChannelsInGroup(group,@"msr limits",0,0,0);
 if(!list){fprintf(stderr,"no list\n");return 1;}
 NSDictionary *active=nil;
 void *sub=IOReportCreateSubscription(NULL,list,&active,0,nil);
 if(!sub||!active){fprintf(stderr,"no subscription\n");return 2;}
 for(int i=0;i<(argc>2?atoi(argv[2]):3);i++){@autoreleasepool{
 uint64_t start=mach_absolute_time();
 NSDictionary *d=IOReportCreateSamples(sub,active,nil);
 uint64_t end=mach_absolute_time();
 if(!d)return 3;
 NSMutableDictionary *row=[NSMutableDictionary dictionary];
 for(NSDictionary *c in d[@"IOReportChannels"]){
 NSString *k=IOReportChannelGetChannelName(c);
 if([k hasPrefix:@"GPU LIMIT "])row[k]=@(IOReportSimpleGetIntegerValue(c,0));
 }
 if(!row.count){fprintf(stderr,"no gpu counters in %lu channels\n",(unsigned long)[d[@"IOReportChannels"] count]);return 4;}
 row[@"start"]=@(start);row[@"end"]=@(end);
 NSData *out=[NSJSONSerialization dataWithJSONObject:row options:0 error:nil];
 fwrite(out.bytes,1,out.length,stdout);puts("");fflush(stdout);usleep(250000);
 }}
}}
