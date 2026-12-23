#import <Cocoa/Cocoa.h>
#import <ApplicationServices/ApplicationServices.h>
static CGEventRef callback(CGEventTapProxy proxy, CGEventType type, CGEventRef event, void *context) {
    if (type==14) {
        NSEvent *n=[NSEvent eventWithCGEvent:event];
        if(n) { printf("subtype=%d keytype=%ld state=%ld flags=0x%llx\n",(int)n.subtype, (long)((n.data1>>16)&0xffff),(long)((n.data1>>8)&0xff),(unsigned long long)CGEventGetFlags(event));fflush(stdout); }
    }
    return event;
}
int main(){ @autoreleasepool {
    printf("listen_permission=%d\n",CGPreflightListenEventAccess());
    CFMachPortRef tap=CGEventTapCreate(kCGSessionEventTap,kCGHeadInsertEventTap,kCGEventTapOptionListenOnly,(1ULL<<14),callback,NULL);
    if(!tap){puts("NO_EVENT_TAP_PERMISSION");return 2;}
    CFRunLoopSourceRef source=CFMachPortCreateRunLoopSource(NULL,tap,0);
    CFRunLoopAddSource(CFRunLoopGetCurrent(),source,kCFRunLoopCommonModes);
    puts("READY_READ_ONLY_60_SECONDS");fflush(stdout);
    CFRunLoopRunInMode(kCFRunLoopDefaultMode,60,false);
    CFRunLoopRemoveSource(CFRunLoopGetCurrent(),source,kCFRunLoopCommonModes);
    CFRelease(source);CFRelease(tap);
}return 0;}
