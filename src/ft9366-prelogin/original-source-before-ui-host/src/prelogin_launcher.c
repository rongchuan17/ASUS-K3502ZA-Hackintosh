/* Wait before exec, so a failed early SkyLight connection is never cached by
 * AppKit in the fingerprint agent. Follows Apple's PreLoginAgents readiness
 * check (CGSessionCopyCurrentDictionary), additionally requiring loginwindow.
 * This executable handles no passwords, templates, GUI input, or USB access.
 */
#include <ApplicationServices/ApplicationServices.h>
#include <SystemConfiguration/SystemConfiguration.h>
#include <Security/AuthSession.h>
#include <assert.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "login_state.h"

#define APP_BIN "/Library/Application Support/ASUSFingerprintLogin/ASUS指纹登录.app/Contents/MacOS/ASUS指纹登录"
enum Action { WAIT, START, USER_ACTIVE, EXPIRED };
static enum Action decide(uid_t uid,bool loginwindow,bool ready,unsigned elapsed) {
    if(uid!=(uid_t)-1 && uid>=500)return USER_ACTIVE;
    if(loginwindow && ready)return START;
    return elapsed>=120 ? EXPIRED:WAIT;
}
static int selftest(void) {
    assert(decide((uid_t)-1,false,false,0)==WAIT);
    assert(decide(0,true,false,1)==WAIT);
    assert(decide(0,true,true,3)==START);
    assert(decide(0,false,true,3)==WAIT);
    assert(decide(501,false,true,0)==USER_ACTIVE);
    assert(decide(501,false,false,0)==USER_ACTIVE);
    assert(decide(501,false,true,120)==USER_ACTIVE);
    assert(decide((uid_t)-1,false,false,120)==EXPIRED);
    assert(decide((uid_t)-1,true,true,0)==START);
    assert(decide(0,true,false,120)==EXPIRED);
    assert(decide(0,true,true,120)==START);
    puts("PASS: unknown session waits; root loginwindow waits for graphics; readiness starts; active user exits; timeout retries.");
    return 0;
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--self-test"))return selftest();
    if(argc!=1 || geteuid()!=0){fprintf(stderr,"Root LoginWindow launcher only.\n");return 2;}
    setvbuf(stderr,NULL,_IONBF,0);
    fprintf(stderr,"prelogin launcher 1.0.2 started; uid=%u\n",geteuid());
    for(unsigned seconds=0;;seconds++){
        uid_t uid=(uid_t)-1;gid_t gid;
        CFStringRef name=SCDynamicStoreCopyConsoleUser(NULL,&uid,&gid);
        bool loginwindow=ft_no_console_user();
        if(name)CFRelease(name);
        bool ready=false;
        /* No graphical API call at all after the user has logged in. */
        if(loginwindow){
            SessionAttributeBits attrs=0;
            OSStatus status=SessionGetInfo(callerSecuritySession,NULL,&attrs);
            CFDictionaryRef session=CGSessionCopyCurrentDictionary();
            ready=session!=NULL && status==errSecSuccess && (attrs & sessionHasGraphicAccess);
            if(session)CFRelease(session);
        }
        enum Action action=decide(uid,loginwindow,ready,seconds);
        if(action==USER_ACTIVE){fprintf(stderr,"prelogin launcher exiting: user session active\n");return 0;}
        if(action==EXPIRED){fprintf(stderr,"prelogin graphics readiness timeout; launchd may retry\n");return 75;}
        if(action==START){
            fprintf(stderr,"prelogin graphics ready after %u seconds; starting original agent\n",seconds);
            execl(APP_BIN,APP_BIN,"--prelogin",(char *)NULL);
            perror("prelogin agent exec failed");return 71;
        }
        if(seconds%5==0){
            SecuritySessionId sid=0;SessionAttributeBits attrs=0;
            OSStatus status=SessionGetInfo(callerSecuritySession,&sid,&attrs);
            fprintf(stderr,"waiting for prelogin graphics; console_uid=%u loginwindow=%s elapsed=%u security_session=%u attrs=0x%x status=%d\n",uid,loginwindow?"yes":"no",seconds,sid,(unsigned)attrs,(int)status);
        }
        sleep(1);
    }
}
