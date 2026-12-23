#import <Cocoa/Cocoa.h>
#import <ApplicationServices/ApplicationServices.h>
#include <assert.h>
// 仅转换已采集确认的无修饰电源事件；不合成新事件、不调用关机 API。
static uint64_t translate(int subtype,int key,int state,uint64_t flags){
 const uint64_t modifiers=kCGEventFlagMaskShift|kCGEventFlagMaskControl|kCGEventFlagMaskAlternate|kCGEventFlagMaskCommand;
 if(subtype==8 && key==6 && (state==10 || state==11) && !(flags&modifiers))return flags|kCGEventFlagMaskControl|1ULL;
 return flags;
}
static CFMachPortRef tap;
static CGEventRef callback(CGEventTapProxy proxy,CGEventType type,CGEventRef event,void *ctx){
 if(type==kCGEventTapDisabledByTimeout || type==kCGEventTapDisabledByUserInput){if(tap)CGEventTapEnable(tap,true);return event;}
 if(type==14){NSEvent *n=[NSEvent eventWithCGEvent:event];if(n && n.subtype==8){
  uint64_t before=CGEventGetFlags(event),after=translate(n.subtype,(n.data1>>16)&65535,(n.data1>>8)&255,before);
  if(after!=before)CGEventSetFlags(event,after);
 }}return event;
}
@interface Helper:NSObject<NSApplicationDelegate>
@property(strong) NSStatusItem *item;
@end
@implementation Helper
-(void)applicationDidFinishLaunching:(NSNotification*)notification{
 if(!AXIsProcessTrusted()){
  [NSApp activateIgnoringOtherApps:YES];NSAlert *a=[NSAlert new];a.messageText=@"需要辅助功能权限";
  a.informativeText=@"请在系统设置 → 隐私与安全性 → 辅助功能中允许 ASUS电源键确认，再重新打开工具。仅转换无修饰电源键事件，不记录普通输入，也不直接关机。未获权限时不安装拦截规则。";
  [a addButtonWithTitle:@"打开设置"];[a addButtonWithTitle:@"退出"];
  if([a runModal]==NSAlertFirstButtonReturn)[[NSWorkspace sharedWorkspace]openURL:[NSURL URLWithString:@"x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"]];[NSApp terminate:nil];return;
 }
 tap=CGEventTapCreate(kCGSessionEventTap,kCGHeadInsertEventTap,kCGEventTapOptionDefault,1ULL<<14,callback,NULL);
 if(!tap){[NSApp activateIgnoringOtherApps:YES];NSAlert *a=[NSAlert new];a.messageText=@"电源键规则未启用";a.informativeText=@"系统未允许建立事件过滤器。请关闭并告知助手。";[a runModal];[NSApp terminate:nil];return;}
 CFRunLoopSourceRef source=CFMachPortCreateRunLoopSource(NULL,tap,0);CFRunLoopAddSource(CFRunLoopGetMain(),source,kCFRunLoopCommonModes);CFRelease(source);
 self.item=[[NSStatusBar systemStatusBar]statusItemWithLength:NSVariableStatusItemLength];self.item.button.title=@"电源键";
 NSMenu *menu=[NSMenu new];NSMenuItem *status=[[NSMenuItem alloc]initWithTitle:@"单按电源键 → 关机选择界面" action:nil keyEquivalent:@""];status.enabled=NO;[menu addItem:status];[menu addItem:NSMenuItem.separatorItem];
 NSMenuItem *quit=[[NSMenuItem alloc]initWithTitle:@"退出并恢复原行为" action:@selector(quit:) keyEquivalent:@""];quit.target=self;[menu addItem:quit];self.item.menu=menu;
}
-(void)quit:(id)sender{if(tap){CGEventTapEnable(tap,false);CFRelease(tap);tap=NULL;}[NSApp terminate:nil];}
@end
int main(int argc,const char **argv){@autoreleasepool{
 if(argc==2 && !strcmp(argv[1],"--self-test")){
  assert(translate(8,6,10,0x100)==0x40101);assert(translate(8,6,11,0x100)==0x40101);
  assert(translate(8,6,10,0x40101)==0x40101);
  assert(translate(8,6,10,0x100100)==0x100100);assert(translate(8,6,10,0x80100)==0x80100);
  assert(translate(8,6,10,0x20100)==0x20100);
  for(int key=0;key<256;key++)if(key!=6)assert(translate(8,key,10,0x100)==0x100);
  assert(translate(7,6,10,0x100)==0x100);assert(translate(8,6,0,0x100)==0x100);
  puts("PASS: 263 mapping checks; only plain power down/up changed. No events posted, no power actions.");return 0;
 }
 NSApplication *app=NSApplication.sharedApplication;Helper *delegate=[Helper new];app.delegate=delegate;[app setActivationPolicy:NSApplicationActivationPolicyAccessory];[app run];
}return 0;}
