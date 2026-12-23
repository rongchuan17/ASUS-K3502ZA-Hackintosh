#import <Cocoa/Cocoa.h>
#import <ApplicationServices/ApplicationServices.h>
static CGEventRef callback(CGEventTapProxy proxy, CGEventType type, CGEventRef event, void *context) {
    if (type==14) {
        NSEvent *n=[NSEvent eventWithCGEvent:event];
        if(n && n.subtype==8) { printf("subtype=%d keytype=%ld state=%ld flags=0x%llx\n",(int)n.subtype, (long)((n.data1>>16)&0xffff),(long)((n.data1>>8)&0xff),(unsigned long long)CGEventGetFlags(event));fflush(stdout); }
    }
    return event;
}
int main(){ @autoreleasepool {
    [NSApplication sharedApplication];
    [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
    [NSApp activateIgnoringOtherApps:YES];
    NSString *dir=[NSHomeDirectory() stringByAppendingPathComponent:@"Library/Logs/ASUS-PowerButton"];
    [[NSFileManager defaultManager] createDirectoryAtPath:dir withIntermediateDirectories:YES attributes:nil error:nil];
    NSString *status=[dir stringByAppendingPathComponent:@"status.txt"];
    if (!CGPreflightListenEventAccess()) {
        CGRequestListenEventAccess();
        [@"permission-required" writeToFile:status atomically:YES encoding:NSUTF8StringEncoding error:nil];
        NSAlert *alert=[NSAlert new];alert.messageText=@"需要输入监控权限";
        alert.informativeText=@"请在系统设置 → 隐私与安全性 → 输入监控中允许 ASUS电源键诊断，然后重新打开本工具。工具只记录媒体键和电源键，不记录普通文字，也不会修改按键或执行关机。";
        [alert addButtonWithTitle:@"打开输入监控设置"];[alert addButtonWithTitle:@"关闭"];
        if([alert runModal]==NSAlertFirstButtonReturn) [[NSWorkspace sharedWorkspace] openURL:[NSURL URLWithString:@"x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent"]];
        return 2;
    }
    NSString *log=[dir stringByAppendingPathComponent:[NSString stringWithFormat:@"events-%.0f.txt",NSDate.date.timeIntervalSince1970]];
    freopen(log.fileSystemRepresentation,"w",stdout);setvbuf(stdout,NULL,_IOLBF,0);
    CFMachPortRef tap=CGEventTapCreate(kCGSessionEventTap,kCGHeadInsertEventTap,kCGEventTapOptionListenOnly,(1ULL<<14),callback,NULL);
    if(!tap){puts("NO_EVENT_TAP_PERMISSION");return 2;}
    CFRunLoopSourceRef source=CFMachPortCreateRunLoopSource(NULL,tap,0);
    CFRunLoopAddSource(CFRunLoopGetCurrent(),source,kCFRunLoopCommonModes);
    NSAlert *alert=[NSAlert new];alert.messageText=@"准备记录按键";
    alert.informativeText=@"点击开始后一分钟内，先按两次 F1（恢复原来的静音状态），再短按电源键，最后按此前有效的徽标键＋电源键。若出现关机界面，请按 Esc 取消。请勿长按电源键。本工具只观察，不会发送按键。";
    [alert addButtonWithTitle:@"开始记录"];[alert addButtonWithTitle:@"取消"];
    if([alert runModal]!=NSAlertFirstButtonReturn) return 0;
    [@"recording-60-seconds" writeToFile:status atomically:YES encoding:NSUTF8StringEncoding error:nil];
    puts("READY_READ_ONLY_60_SECONDS");fflush(stdout);
    CFRunLoopRunInMode(kCFRunLoopDefaultMode,60,false);
    CFRunLoopRemoveSource(CFRunLoopGetCurrent(),source,kCFRunLoopCommonModes);
    CFRelease(source);CFRelease(tap);
    [@"finished" writeToFile:status atomically:YES encoding:NSUTF8StringEncoding error:nil];
}return 0;}
