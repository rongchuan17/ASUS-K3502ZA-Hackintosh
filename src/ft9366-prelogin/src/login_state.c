#include "login_state.h"
#include <SystemConfiguration/SystemConfiguration.h>
#include <libproc.h>
#include <sys/proc_info.h>
#include <sys/stat.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>

bool ft_prelogin_policy(bool haveName,uid_t uid,bool namedLoginWindow,
                       bool consoleStatOK,uid_t consoleOwner,pid_t rootLoginPID){
    if(!consoleStatOK || consoleOwner!=0 || rootLoginPID<=0)return false;
    if(haveName)return uid==0 && namedLoginWindow;
    return uid==(uid_t)-1 || uid==0;
}
static bool rootLoginProcess(pid_t pid){
    if(pid<=0)return false;
    struct proc_bsdinfo info={0};char path[PROC_PIDPATHINFO_MAXSIZE]={0};
    if(proc_pidinfo(pid,PROC_PIDTBSDINFO,0,&info,sizeof(info))!=sizeof(info) || info.pbi_uid!=0)return false;
    return proc_pidpath(pid,path,sizeof(path))>0 &&
        !strcmp(path,"/System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow");
}
pid_t ft_root_loginwindow_pid(void){
    static _Atomic pid_t cached=0;
    pid_t old=atomic_load(&cached);if(rootLoginProcess(old))return old;
    atomic_store(&cached,0);
    int bytes=proc_listpids(PROC_ALL_PIDS,0,NULL,0);if(bytes<=0)return 0;
    int capacity=bytes+1024;pid_t *pids=calloc(1,(size_t)capacity);if(!pids)return 0;
    int used=proc_listpids(PROC_ALL_PIDS,0,pids,capacity);pid_t found=0;
    for(int i=0;i<used/(int)sizeof(pid_t);i++)if(rootLoginProcess(pids[i])){found=pids[i];break;}
    free(pids);atomic_store(&cached,found);return found;
}
bool ft_no_console_user(void){
    uid_t uid=(uid_t)-1;gid_t gid;
    CFStringRef name=SCDynamicStoreCopyConsoleUser(NULL,&uid,&gid);
    bool haveName=name!=NULL,namedLoginWindow=name && CFEqual(name,CFSTR("loginwindow"));
    if(name)CFRelease(name);
    struct stat st={0};bool consoleOK=stat("/dev/console",&st)==0;
    /* Reject logged-in and unknown named accounts without scanning processes. */
    if(!consoleOK || st.st_uid!=0 || (haveName && !(uid==0 && namedLoginWindow)))return false;
    return ft_prelogin_policy(haveName,uid,namedLoginWindow,consoleOK,st.st_uid,ft_root_loginwindow_pid());
}
