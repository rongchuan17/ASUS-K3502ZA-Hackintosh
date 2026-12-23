/* Root-only credential broker. No password in argv, stdout, logs, or files.
 * The enrolled snapshot can be replaced only after checking the account password.
 * Raw secret buffers are wiped; Cocoa / Security also have transient allocations.
 */
#import "prelogin.h"
#import <OpenDirectory/OpenDirectory.h>
#import <Security/Security.h>
#include "ft9366_macos.h"
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/stat.h>
#include <sys/resource.h>
#include <fcntl.h>
#include <pwd.h>
#include <signal.h>
#include <unistd.h>
#include <errno.h>
#include <libproc.h>

static NSString *account;
static uid_t accountUID;
static SecKeychainRef keychain;

static OSStatus findCredential(SecKeychainItemRef *item, UInt32 *len,void **data) {
    const char *a=account.UTF8String;
    return SecKeychainFindGenericPassword(keychain,(UInt32)strlen(FT_SERVICE),FT_SERVICE,
                                          (UInt32)strlen(a),a,len,data,item);
}
static bool hasCredential(void) {
    SecKeychainItemRef item=NULL;OSStatus s=findCredential(&item,NULL,NULL);
    if(item)CFRelease(item);return s==errSecSuccess;
}
static OSStatus credentialReadStatus(void) {
    UInt32 len=0;void *bytes=NULL;OSStatus s=findCredential(NULL,&len,&bytes);
    if(s==errSecSuccess && (!len || len>=FT_MAX_SECRET))s=errSecParam;
    if(bytes){ft_wipe(bytes,len);SecKeychainItemFreeContent(NULL,bytes);}
    return s;
}
static OSStatus saveCredential(const void *bytes,uint32_t len) {
    SecKeychainItemRef item=NULL;OSStatus s=findCredential(&item,NULL,NULL);
    if(s==errSecSuccess) {
        /* Password was verified with OpenDirectory before reaching this code.
         * As item owner, renew the creator ACL for this updated signed broker.
         * Failure preserves the old item and returns an error to native setup. */
        SecAccessRef access=NULL;
        s=SecAccessCreate(CFSTR("ASUS 开机指纹登录凭据"),NULL,&access);
        if(s==errSecSuccess)s=SecKeychainItemSetAccess(item,access);
        if(access)CFRelease(access);
        if(s==errSecSuccess)s=SecKeychainItemModifyAttributesAndData(item,NULL,len,bytes);
    }
    else if(s==errSecItemNotFound) {
        const char *a=account.UTF8String;
        s=SecKeychainAddGenericPassword(keychain,(UInt32)strlen(FT_SERVICE),FT_SERVICE,
                                       (UInt32)strlen(a),a,len,bytes,&item);
    }
    if(item)CFRelease(item);return s;
}
static int loadSnapshot(FtTemplateSet sets[16]) {
    char names[16][64];return ft_store_load_all_in_directory(FT_BASE "/fingers",0,names,sets,16);
}
static void freeSets(FtTemplateSet sets[16],int n) {
    for(int i=0;i<n;i++)ft_tset_free(&sets[i]);
}
static bool snapshot(NSString **pending) {
    char names[16][64];FtTemplateSet sets[16]={0};
    int n=ft_store_load_all_for_user(account.UTF8String,names,sets,16);
    if(n<=0)return false;
    char temp[]=FT_BASE "/.fingers.XXXXXX";
    if(!mkdtemp(temp)){freeSets(sets,n);return false;}
    bool ok=true;
    uint8_t *packed=malloc(FT_TEMPLATE_PACKED_SIZE);
    for(int i=0;packed && ok && i<n;i++){
        NSString *path=[NSString stringWithFormat:@"%s/%02d.fttpl",temp,i];
        int fd=open(path.fileSystemRepresentation,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);
        if(fd<0){ok=false;break;}
        uint32_t cnt=(uint32_t)sets[i].count;
        uint8_t hdr[12]={'F','T','9','3','6','6','T','1',cnt&255,(cnt>>8)&255,(cnt>>16)&255,(cnt>>24)&255};
        ok=write(fd,hdr,12)==12;
        for(size_t j=0;ok && j<sets[i].count;j++){
            ft_template_pack(&sets[i].items[j],packed);
            ok=write(fd,packed,FT_TEMPLATE_PACKED_SIZE)==FT_TEMPLATE_PACKED_SIZE;
        }
        if(fsync(fd))ok=false;
        close(fd);
    }
    if(!packed)ok=false;
    if(packed){ft_wipe(packed,FT_TEMPLATE_PACKED_SIZE);free(packed);}
    freeSets(sets,n);
    if(ok)*pending=@(temp);
    else [[NSFileManager defaultManager]removeItemAtPath:@(temp) error:NULL];
    return ok;
}
static void reply(int fd,uint8_t status,const char *msg){ft_send(fd,status,msg,(uint32_t)strlen(msg));}
static bool verifyAccountPassword(const void *p,uint32_t n){
    NSString *pw=[[NSString alloc]initWithBytes:p length:n encoding:NSUTF8StringEncoding];
    if(!pw || !pw.length)return false;
    ODNode *node=[ODNode nodeWithSession:ODSession.defaultSession type:kODNodeTypeLocalNodes error:NULL];
    ODRecord *record=[node recordWithRecordType:kODRecordTypeUsers name:account attributes:@[kODAttributeTypeRecordName] error:NULL];
    return record && [record verifyPassword:pw error:NULL];
}
static void store(int fd,uid_t peer,const void *p,uint32_t n){
    if(peer!=accountUID || ft_console_uid()!=accountUID){reply(fd,FT_DENIED,"Configuration requires the signed-in target account.");return;}
    if(!n || n>=FT_MAX_SECRET || memchr(p,0,n) || !verifyAccountPassword(p,n)){
        reply(fd,FT_ERROR,"Account password validation failed.");return;
    }
    NSString *pending=nil;
    if(!snapshot(&pending)){reply(fd,FT_ERROR,"No valid enrollment or snapshot write failed.");return;}
    OSStatus s=saveCredential(p,n);
    if(s!=errSecSuccess){
        [[NSFileManager defaultManager]removeItemAtPath:pending error:NULL];
        char msg[96];snprintf(msg,sizeof(msg),"System keychain write failed (%d).",(int)s);
        reply(fd,FT_ERROR,msg);return;
    }
    NSFileManager *fm=NSFileManager.defaultManager;
    NSString *dest=@FT_BASE "/fingers", *old=@FT_BASE "/.fingers.previous";
    [fm removeItemAtPath:old error:NULL];
    BOOL existed=[fm fileExistsAtPath:dest];
    if(existed && ![fm moveItemAtPath:dest toPath:old error:NULL]){
        [fm removeItemAtPath:pending error:NULL];reply(fd,FT_ERROR,"Snapshot replacement failed.");return;
    }
    if(![fm moveItemAtPath:pending toPath:dest error:NULL]){
        if(existed)[fm moveItemAtPath:old toPath:dest error:NULL];
        [fm removeItemAtPath:pending error:NULL];reply(fd,FT_ERROR,"Snapshot commit failed.");return;
    }
    [fm removeItemAtPath:old error:NULL];
    reply(fd,FT_OK,"System credential and protected enrollment configured.");
    fprintf(stderr,"credential configured; protected enrollment committed\n");
}
static bool cancel(void *ctx){
    int fd=*(int *)ctx;char c;
    ssize_t n=recv(fd,&c,1,MSG_PEEK|MSG_DONTWAIT);
    return !ft_at_loginwindow() || n==0 || n>0 || (n<0 && errno!=EAGAIN && errno!=EWOULDBLOCK && errno!=EINTR);
}
static void verify(int fd,uid_t peer){
    if(peer!=0 || !ft_at_loginwindow()){reply(fd,FT_DENIED,"Not the login window.");return;}
    pid_t peerPID=0;socklen_t peerLen=sizeof(peerPID);char peerPath[PROC_PIDPATHINFO_MAXSIZE]={0};
    if(getsockopt(fd,SOL_LOCAL,LOCAL_PEERPID,&peerPID,&peerLen) ||
       proc_pidpath(peerPID,peerPath,sizeof(peerPath))<=0 || strcmp(peerPath,FT_APP_BIN)){
        reply(fd,FT_DENIED,"Expected root loginwindow agent.");return;
    }
    fprintf(stderr,"prelogin verify request accepted; agent_pid=%d\n",peerPID);
    FtTemplateSet sets[16]={0};int n=loadSnapshot(sets);
    if(!n || !hasCredential()){freeSets(sets,n);reply(fd,FT_ERROR,"Setup required.");return;}
    char err[256];FtDevice *dev=ft_dev_open(err,sizeof(err));
    if(!dev){fprintf(stderr,"sensor open failed: %s\n",err);freeSets(sets,n);reply(fd,FT_RETRY,"Sensor unavailable.");return;}
    fprintf(stderr,"sensor opened; waiting for touch\n");
    FtTouchCapture *cap=calloc(1,sizeof(*cap));bool matched=false;
    if(cap){
        int r=ft_dev_wait_touch_cb(dev,8,cancel,&fd,cap,err,sizeof(err));
        fprintf(stderr,"touch wait result=%d\n",r);
        if(r==0 && !cancel(&fd)){
            for(int i=0;i<n;i++)if(ft_match_capture(cap,&sets[i],NULL)){matched=true;break;}
            fprintf(stderr,"captured touch; matched=%s\n",matched?"yes":"no");
            /* Require lifting the finger before another attempt. */
            ft_dev_wait_removal_cb(dev,3,cancel,&fd,err,sizeof(err));
        }
        ft_wipe(cap,sizeof(*cap));free(cap);
    }
    ft_dev_close(dev);freeSets(sets,n);
    if(!matched || cancel(&fd)){reply(fd,FT_RETRY,"No match or cancelled.");return;}
    UInt32 len=0;void *secret=NULL;
    OSStatus s=findCredential(NULL,&len,&secret);
    if(s==errSecSuccess && len && len<FT_MAX_SECRET && !cancel(&fd)){
        ft_send(fd,FT_OK,secret,len);
        fprintf(stderr,"fingerprint matched at login window\n");
    }else {fprintf(stderr,"credential unavailable after match; status=%d\n",(int)s);reply(fd,FT_ERROR,"Credential unavailable.");}
    if(secret){ft_wipe(secret,len);SecKeychainItemFreeContent(NULL,secret);}
}
int main(int argc,const char **argv){@autoreleasepool{
    (void)argc;(void)argv;
    if(geteuid()!=0){fprintf(stderr,"Root service only.\n");return 1;}
    struct rlimit noCore={0,0};setrlimit(RLIMIT_CORE,&noCore);umask(0077);
    signal(SIGPIPE,SIG_IGN);SecKeychainSetUserInteractionAllowed(false);
    NSDictionary *cfg=ft_config();account=cfg[@"Account"];
    struct passwd *pw=account ? getpwnam(account.UTF8String):NULL;
    if(!pw || pw->pw_uid<500 || pw->pw_uid!=[cfg[@"UID"]unsignedIntValue])return 2;
    accountUID=pw->pw_uid;
    if(SecKeychainOpen("/Library/Keychains/System.keychain",&keychain)!=errSecSuccess)return 3;
    int server=socket(AF_UNIX,SOCK_STREAM,0);if(server<0)return 4;
    struct stat st;
    if(!lstat(FT_SOCKET,&st)){
        if(!S_ISSOCK(st.st_mode)||st.st_uid!=accountUID){close(server);return 5;}
        unlink(FT_SOCKET);
    }
    struct sockaddr_un addr={0};addr.sun_family=AF_UNIX;
    strlcpy(addr.sun_path,FT_SOCKET,sizeof(addr.sun_path));
    if(bind(server,(struct sockaddr *)&addr,sizeof(addr)) || chown(FT_SOCKET,accountUID,0) || chmod(FT_SOCKET,0600) || listen(server,8))return 6;
    fprintf(stderr,"prelogin credential service 1.0.2 ready\n");
    for(;;){@autoreleasepool{
        int fd=accept(server,NULL,NULL);if(fd<0){if(errno==EINTR)continue;return 7;}
        uid_t uid;gid_t gid;int yes=1;
        struct timeval t={5,0};
        setsockopt(fd,SOL_SOCKET,SO_NOSIGPIPE,&yes,sizeof(yes));
        setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&t,sizeof(t));
        setsockopt(fd,SOL_SOCKET,SO_SNDTIMEO,&t,sizeof(t));
        uint8_t cmd=0;uint32_t n=0;uint8_t payload[FT_MAX_SECRET]={0};
        if(!getpeereid(fd,&uid,&gid) && (uid==0 || uid==accountUID) && ft_receive(fd,&cmd,payload,&n,sizeof(payload))){
            if(cmd==FT_STATUS && n==0){
                FtTemplateSet sets[16]={0};int count=loadSnapshot(sets);freeSets(sets,count);
                OSStatus readStatus=credentialReadStatus();
                char msg[320];snprintf(msg,sizeof(msg),"account=%s credential=%s protected_fingers=%d loginwindow=%s readable=%s keychain_status=%d",account.UTF8String,hasCredential()?"yes":"no",count,ft_at_loginwindow()?"yes":"no",readStatus==errSecSuccess?"yes":"no",(int)readStatus);
                reply(fd,FT_OK,msg);
            }else if(cmd==FT_STORE)store(fd,uid,payload,n);
            else if(cmd==FT_VERIFY && n==0)verify(fd,uid);
            else reply(fd,FT_DENIED,"Unsupported request.");
        }
        ft_wipe(payload,sizeof(payload));close(fd);
    }}
}}
