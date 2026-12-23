#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/message.h>
#include <assert.h>
static SEL g_sel_commandBuffer;
static int g_mip_fix_off,failures,created,freed,attempts,generated,copies,failWidth,callbacks;
static uint64_t g_stat_mipfix_calls,g_stat_mipfix_levels,g_stat_mipfix_fallbacks;
static BOOL xe_is_igblit(id s){return YES;}
static void xe_mip_failed(id t){failures++;}
static void gen(id s,SEL c,id t){generated++;}
static IMP g_gen_mip=(IMP)gen;
#include "b.h"
@interface Temp:NSObject @end
@implementation Temp
-(void)dealloc{freed++;[super dealloc];}
@end
@interface Multi:NSObject { @public void (^completion)(id); } @end
@implementation Multi
-(NSUInteger)width{return 3;}
-(NSUInteger)height{return 32;}
-(NSUInteger)mipmapLevelCount{return 6;}
-(NSUInteger)sampleCount{return 1;}
-(NSUInteger)arrayLength{return 16;}
-(MTLTextureType)textureType{return MTLTextureType2DArray;}
-(MTLPixelFormat)pixelFormat{return MTLPixelFormatRGBA8Unorm;}
-(id)device{return self;}
-(id)commandBuffer{return self;}
-(id)newTextureWithDescriptor:(MTLTextureDescriptor*)d{
 attempts++;
 if(d.width==failWidth)return nil;
 created++;return [Temp new];
}
-(void)addCompletedHandler:(void(^)(id))cb{assert(!completion);completion=[cb copy];callbacks++;}
-(void)copyFromTexture:(id)t sourceSlice:(NSUInteger)sl sourceLevel:(NSUInteger)l sourceOrigin:(MTLOrigin)o sourceSize:(MTLSize)size toTexture:(id)dest destinationSlice:(NSUInteger)ds destinationLevel:(NSUInteger)dl destinationOrigin:(MTLOrigin)doo{assert(t&&dest);copies++;}
@end
int main(){@autoreleasepool{
 g_sel_commandBuffer=@selector(commandBuffer);
 Multi *m=[Multi new];
 for(int i=0;i<3;i++){
  failWidth=i==0?3:i==1?8:0;
  attempts=created=freed=0;
  mip_b(m,NULL,(id)m);
  if(i<2){
   assert(failures==i+1 && !generated && !callbacks && !copies && created==i && freed==i && attempts==i+2);
  }else{
   assert(attempts==2 && created==2 && freed==0 && generated==32 && copies==16*14 && callbacks==1);
   m->completion(m);[m->completion release];m->completion=nil;assert(freed==2);
  }
  printf("failWidth=%d alloc=%d freed=%d copies=%d generated=%d completedHandlers=%d PASS\n",failWidth,created,freed,copies,generated,callbacks);
 }
 assert(g_stat_mipfix_calls==1 && g_stat_mipfix_fallbacks==2);
 [m release];
}}
