#import <Metal/Metal.h>
#import <Foundation/Foundation.h>
#include <mach/mach_time.h>
#include <unistd.h>
#include <stdio.h>
#include <sys/resource.h>
static unsigned long long micros(struct timeval v){return (unsigned long long)v.tv_sec*1000000+v.tv_usec;}
int main(void){@autoreleasepool{
 struct rusage a,b;
 puts("ready");fflush(stdout);
 usleep(300000);
 getrusage(RUSAGE_SELF,&a);
 uint64_t t=mach_absolute_time();
 id<MTLDevice> dev=MTLCreateSystemDefaultDevice();
 uint64_t end=mach_absolute_time();
 getrusage(RUSAGE_SELF,&b);
 printf("start %llu end %llu wall_us %llu user_us %llu sys_us %llu faults %ld %ld device %s\n",t,end,(end-t)/1000,micros(b.ru_utime)-micros(a.ru_utime),micros(b.ru_stime)-micros(a.ru_stime),b.ru_minflt-a.ru_minflt,b.ru_majflt-a.ru_majflt,dev.name.UTF8String);
 fflush(stdout);usleep(900000);
 return dev?0:1;
}}
