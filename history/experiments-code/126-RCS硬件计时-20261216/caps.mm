#import <Metal/Metal.h>
#import <Foundation/Foundation.h>
int main(){@autoreleasepool{
id<MTLDevice> d=MTLCreateSystemDefaultDevice();
if(!d)return 2;
printf("draw %d stage %d\n",[d supportsCounterSampling:MTLCounterSamplingPointAtDrawBoundary],[d supportsCounterSampling:MTLCounterSamplingPointAtStageBoundary]);
for(id<MTLCounterSet> s in d.counterSets)printf("%s %zu\n",s.name.UTF8String,s.counters.count);
for(int i=0;i<4;i++){MTLTimestamp cpu,gpu;[d sampleTimestamps:&cpu gpuTimestamp:&gpu];printf("%llu %llu\n",cpu,gpu);}
}}
