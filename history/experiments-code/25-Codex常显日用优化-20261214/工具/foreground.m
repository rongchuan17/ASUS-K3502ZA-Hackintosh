// A small independent AppKit foreground window. No interaction with the chat client.
#import <AppKit/AppKit.h>
#import <CoreGraphics/CoreGraphics.h>
#include <time.h>
static void emit(void){
 @autoreleasepool{
  NSRunningApplication *front=NSWorkspace.sharedWorkspace.frontmostApplication;
  NSString *who=front.bundleIdentifier?:@"unknown";
  NSString *category=front.processIdentifier==getpid()?@"reference":[who isEqual:@"com.openai.codex"]?@"chat":@"other";
  printf("%.6f %s\n",NSDate.date.timeIntervalSince1970,category.UTF8String);fflush(stdout);
 }
}
int main(int argc,char **argv){@autoreleasepool{
 if(argc!=2)return 1;
 int n=atoi(argv[1]);if(n<1||n>240)return 2;
 [NSApplication sharedApplication];
 [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];[NSApp finishLaunching];
 NSArray *list=CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly|kCGWindowListExcludeDesktopElements,kCGNullWindowID));
 CGRect ref=CGRectZero;
 for(NSDictionary *z in list){
  if(![@[@"ChatGPT",@"Codex"] containsObject:z[(id)kCGWindowOwnerName]])continue;
  CGRect b=CGRectZero;
  if(CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)z[(id)kCGWindowBounds],&b)&&b.size.width*b.size.height>ref.size.width*ref.size.height)ref=b;
 }
 if(CGRectIsEmpty(ref))return 3;
 NSRect s=NSScreen.mainScreen.visibleFrame;
 CGFloat x=NSMinX(s)+20;
 if(CGRectGetMinX(ref)-x<322)x=NSMaxX(s)-328;
 if(x<CGRectGetMaxX(ref)&&x+308>CGRectGetMinX(ref))return 4;
 NSRect rect=NSMakeRect(x,NSMidY(s)-54,308,110);
 NSWindow *w=[[NSWindow alloc]initWithContentRect:rect styleMask:NSWindowStyleMaskTitled|NSWindowStyleMaskClosable backing:NSBackingStoreBuffered defer:NO];
 w.title=@"前台窗口对照";w.releasedWhenClosed=NO;
 NSTextField *t=[NSTextField wrappingLabelWithString:@"正在测量双窗口流畅度。\n请让聊天窗口保持可见。\n测试结束后此窗口会自动关闭。"];
 t.font=[NSFont systemFontOfSize:14];t.frame=NSMakeRect(18,8,276,87);[w.contentView addSubview:t];
 [w makeKeyAndOrderFront:nil];[NSApp activateIgnoringOtherApps:YES];
 NSDate *until=[NSDate dateWithTimeIntervalSinceNow:n];
 while(w.visible && until.timeIntervalSinceNow>0){
  emit();
  NSDate *end=[NSDate dateWithTimeIntervalSinceNow:1];
  while(w.visible && end.timeIntervalSinceNow>0){
   NSEvent *ev=[NSApp nextEventMatchingMask:NSEventMaskAny untilDate:end inMode:NSDefaultRunLoopMode dequeue:YES];
   if(ev)[NSApp sendEvent:ev];
   [NSApp updateWindows];
  }
 }
 emit();[w orderOut:nil];return 0;
}}
