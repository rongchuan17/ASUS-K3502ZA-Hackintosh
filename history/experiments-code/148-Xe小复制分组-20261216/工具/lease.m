// Each range belongs to one command buffer. Never share a byte between copies.
static char xe_pack_key;
__attribute__((visibility("hidden")))
@interface XeSmallCopyGroup28 : NSObject {
@public
  id<MTLBuffer> buffer;
  NSUInteger used;
}
@end
@implementation XeSmallCopyGroup28
- (void)dealloc {
  if (buffer) {
    xe_tmp_track_inflight(XE_TMP_T0_SZ, false);
    [buffer release];
  }
  [super dealloc];
}
@end
static BOOL xe_pack_take(XeSmallCopyGroup28 *group, NSUInteger bytes, NSUInteger *base) {
  if (!group || !bytes || bytes > 16384u) return NO;
  const NSUInteger span = (bytes + 63u + 63u) & ~(NSUInteger)63;
  @synchronized(group) {
    if (!group->buffer || group->used > XE_TMP_T0_SZ - span) return NO;
    *base = group->used;
    group->used += span;
    return YES;
  }
}
static id<MTLBuffer> xe_pack_buffer(id<MTLCommandBuffer> cb,id<MTLDevice> dev,NSUInteger bytes,NSUInteger *base) {
  XeSmallCopyGroup28 *group=objc_getAssociatedObject(cb,&xe_pack_key);
  if (group && group->buffer.device==dev && xe_pack_take(group,bytes,base))
    return group->buffer;
  group = [[XeSmallCopyGroup28 alloc] init];
  if (!group) return nil;
  @try {
    group->buffer=xe_tmp_get(dev,0,NULL);
    if (!xe_pack_take(group,bytes,base)) return nil;
    [cb addCompletedHandler:^(id<MTLCommandBuffer> done) {
      if (objc_getAssociatedObject(done,&xe_pack_key)==group)
        objc_setAssociatedObject(done,&xe_pack_key,nil,OBJC_ASSOCIATION_RETAIN);
      id<MTLBuffer> b=group->buffer;
      group->buffer=nil;
      if (b) xe_tmp_put(dev,0,XE_TMP_T0_SZ,b);
    }];
    objc_setAssociatedObject(cb,&xe_pack_key,group,OBJC_ASSOCIATION_RETAIN);
    return group->buffer;
  } @finally { [group release]; }
}
