#import <AppKit/AppKit.h>
#import <CoreGraphics/CoreGraphics.h>
int main(int argc,char **argv){@autoreleasepool{
 if(argc!=2)return 2;
 NSString *path=[NSString stringWithUTF8String:argv[1]];
 [NSApplication sharedApplication];
 [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
 [NSApp finishLaunching];
 NSScreen *s=NSScreen.mainScreen;
 NSRect a=s.visibleFrame;
 CGFloat x=NSMaxX(a)-252;
 NSArray *ws=CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly|kCGWindowListExcludeDesktopElements,kCGNullWindowID));
 for(NSDictionary *w in ws){
  NSString *app=w[(id)kCGWindowOwnerName];
  if(!([app isEqual:@"ChatGPT"]||[app isEqual:@"Codex"]))continue;
  NSDictionary *b=w[(id)kCGWindowBounds];
  if([b[@"Width"] doubleValue]>400 && [b[@"X"] doubleValue]+[b[@"Width"] doubleValue]/2>NSMidX(a)) x=NSMinX(a)+16;
 }
 NSWindow *win=[[NSWindow alloc] initWithContentRect:NSMakeRect(x,NSMaxY(a)-150,236,84) styleMask:NSWindowStyleMaskTitled|NSWindowStyleMaskClosable backing:NSBackingStoreBuffered defer:NO];
 win.releasedWhenClosed=NO;win.title=@"显示性能测试";
 NSTextField *t=[NSTextField wrappingLabelWithString:@"正在测量其他窗口在前台时的流畅度。测试结束后自动关闭。"];
 t.frame=NSMakeRect(16,10,204,60);t.font=[NSFont systemFontOfSize:14];[win.contentView addSubview:t];
 [win makeKeyAndOrderFront:nil];[NSApp activateIgnoringOtherApps:YES];
 NSDate *end=[NSDate dateWithTimeIntervalSinceNow:245];
 while(win.isVisible && end.timeIntervalSinceNow>0 && ![NSFileManager.defaultManager fileExistsAtPath:path])@autoreleasepool{
  NSEvent *ev=[NSApp nextEventMatchingMask:NSEventMaskAny untilDate:[NSDate dateWithTimeIntervalSinceNow:.4] inMode:NSDefaultRunLoopMode dequeue:YES];
  if(ev)[NSApp sendEvent:ev];[NSApp updateWindows];
 }
 [win close]; return 0;
}}
