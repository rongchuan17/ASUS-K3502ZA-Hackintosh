#import <Cocoa/Cocoa.h>
#import <ApplicationServices/ApplicationServices.h>
static NSString *statusPath;
static void status(NSString *s){[s writeToFile:statusPath atomically:YES encoding:NSUTF8StringEncoding error:nil];}
static CGEventRef observe(CGEventTapProxy proxy,CGEventType type,CGEventRef event,void *ctx){
 if(type==14){NSEvent *n=[NSEvent eventWithCGEvent:event];
  if(n && n.subtype==8){printf("t=%.3f subtype=8 keytype=%ld state=%ld flags=0x%llx\n",NSDate.date.timeIntervalSince1970,(long)((n.data1>>16)&65535),(long)((n.data1>>8)&255),(unsigned long long)CGEventGetFlags(event));fflush(stdout);}}
 return event;
}
@interface Observer : NSObject <NSApplicationDelegate>
@property(strong) NSWindow *window;
@property(strong) NSTextField *label;
@property(assign) CFMachPortRef tap;
@property(assign) CFRunLoopSourceRef source;
@property(assign) int seconds;
@end
@implementation Observer
-(void)applicationDidFinishLaunching:(NSNotification*)note {
 NSString *dir=[NSHomeDirectory() stringByAppendingPathComponent:@"Library/Logs/ASUS-PowerButton"];
 [[NSFileManager defaultManager] createDirectoryAtPath:dir withIntermediateDirectories:YES attributes:nil error:nil];
 statusPath=[dir stringByAppendingPathComponent:@"status.txt"];
 self.window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,540,360) styleMask:NSWindowStyleMaskTitled|NSWindowStyleMaskClosable backing:NSBackingStoreBuffered defer:NO];
 self.window.title=@"ASUS 电源键诊断（只读）";
 self.label=[NSTextField wrappingLabelWithString:@""];self.label.frame=NSMakeRect(24,50,492,284);self.label.font=[NSFont systemFontOfSize:16];[self.window.contentView addSubview:self.label];
 NSButton *button=[NSButton buttonWithTitle:@"结束记录并退出" target:self action:@selector(stop:)];button.frame=NSMakeRect(190,12,160,32);[self.window.contentView addSubview:button];
 [self.window center];[self.window makeKeyAndOrderFront:nil];[NSApp activateIgnoringOtherApps:YES];
 if(!CGPreflightListenEventAccess()){
  status(@"permission-required");self.label.stringValue=@"需要重新确认输入监控权限。\n\n请到系统设置 → 隐私与安全性 → 输入监控，开启 ASUS电源键诊断，然后退出并重新打开工具。\n\n尚未开始记录。";CGRequestListenEventAccess();return;
 }
 NSString *log=[dir stringByAppendingPathComponent:[NSString stringWithFormat:@"events-window-%.0f.txt",NSDate.date.timeIntervalSince1970]];
 freopen(log.fileSystemRepresentation,"w",stdout);setvbuf(stdout,NULL,_IOLBF,0);
 self.tap=CGEventTapCreate(kCGSessionEventTap,kCGHeadInsertEventTap,kCGEventTapOptionListenOnly,1ULL<<14,observe,NULL);
 if(!self.tap){status(@"tap-unavailable");self.label.stringValue=@"未能建立只读观察器，尚未记录。请关闭工具并告知助手。";return;}
 self.source=CFMachPortCreateRunLoopSource(NULL,self.tap,0);CFRunLoopAddSource(CFRunLoopGetMain(),self.source,kCFRunLoopCommonModes);
 self.seconds=60;status(@"recording-window-60-seconds");puts("READY_READ_ONLY_60_SECONDS");[self updateLabel];
 [NSTimer scheduledTimerWithTimeInterval:1 repeats:YES block:^(NSTimer *timer){self.seconds--;if(self.seconds<=0){[timer invalidate];[self stop:nil];}else [self updateLabel];}];
}
-(void)updateLabel{self.label.stringValue=[NSString stringWithFormat:@"正在只读记录，剩余 %d 秒\n\n① 按两次 F1（恢复原来的静音状态）。\n② 短按一次电源键。\n③ 按此前有效的徽标键＋电源键。\n\n出现关机界面请按 Esc 取消。请勿长按电源键。\n不记录普通文字，不修改或发送按键。",self.seconds];}
-(void)stop:(id)sender{if(self.source){CFRunLoopRemoveSource(CFRunLoopGetMain(),self.source,kCFRunLoopCommonModes);CFRelease(self.source);self.source=NULL;}if(self.tap){CFRelease(self.tap);self.tap=NULL;}status(@"finished-window");[NSApp terminate:nil];}
-(BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication*)app{status(@"closed-window");return YES;}
@end
int main(){@autoreleasepool{NSApplication *app=[NSApplication sharedApplication];Observer *delegate=[Observer new];app.delegate=delegate;[app setActivationPolicy:NSApplicationActivationPolicyRegular];[app run];}return 0;}
