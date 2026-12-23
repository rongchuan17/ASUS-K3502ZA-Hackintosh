#import <AppKit/AppKit.h>
int main(int argc,char **argv){@autoreleasepool{
 NSWorkspace *w=NSWorkspace.sharedWorkspace;
 if(argc==1){
 NSRunningApplication *front=w.frontmostApplication;
 printf("front %d %s\n",front.processIdentifier,front.bundleIdentifier.UTF8String);
 NSArray *info=CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly|kCGWindowListExcludeDesktopElements,kCGNullWindowID));
 for(NSDictionary *v in info){
 NSDictionary *r=v[@"kCGWindowBounds"];int h=[r[@"Height"] intValue],b=[r[@"Width"] intValue],pid=[v[@"kCGWindowOwnerPID"] intValue];
 if(h*b>10000)printf("%d %s %d %d %d %s\n",pid,[v[@"kCGWindowOwnerName"] UTF8String],[v[@"kCGWindowLayer"] intValue],b,h,[NSRunningApplication runningApplicationWithProcessIdentifier:pid].bundleIdentifier.UTF8String);
 }return 0;}
 NSRunningApplication *app=[NSRunningApplication runningApplicationWithProcessIdentifier:atoi(argv[1])];
 if(!app || ![app.bundleIdentifier isEqual:@"com.openai.codex"])return 2;
 if(argc==2){printf("%d %d\n",app.hidden,app.active);return 0;}
 if(!strcmp(argv[2],"hide"))return [app hide]?0:3;
 if(!strcmp(argv[2],"show"))return [app unhide]?0:4;
 if(!strcmp(argv[2],"front"))return [app activateWithOptions:0]?0:5;
 return 1;
}}
