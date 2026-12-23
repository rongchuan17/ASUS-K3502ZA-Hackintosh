// Only report whether the Codex chat client is frontmost. Keep no titles or content.
#import <AppKit/AppKit.h>
#include <unistd.h>
int main(int argc, char **argv){
 if(argc!=2||atoi(argv[1])<1||atoi(argv[1])>400)return 1;
 for(int i=0;i<atoi(argv[1]);i++)@autoreleasepool{
  NSRunningApplication *a=NSWorkspace.sharedWorkspace.frontmostApplication;
  BOOL chat=[a.bundleIdentifier isEqual:@"com.openai.codex"]||[a.localizedName isEqual:@"ChatGPT"]||[a.localizedName isEqual:@"Codex"];
  printf("%.6f %s\n",NSDate.date.timeIntervalSince1970,chat?"chat":(a?"other":"unknown"));fflush(stdout);sleep(1);
 }
 return 0;
}
