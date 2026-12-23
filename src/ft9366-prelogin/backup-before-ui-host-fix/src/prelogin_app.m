#import <Cocoa/Cocoa.h>
#import <ApplicationServices/ApplicationServices.h>
#import <Security/Security.h>
#import "prelogin.h"
#include <sys/resource.h>
#include <sys/socket.h>
#include <signal.h>
#include <unistd.h>
#include "login_state.h"

/* A LoginWindow session agent, not a system GUI daemon. Secret text is assigned
 * directly to the verified loginwindow secure AX field, never to a global event
 * stream. The only synthetic key is Return. Manual login remains available. */
static id axGet(AXUIElementRef e,CFStringRef attr){
    CFTypeRef value=NULL;
    if(AXUIElementCopyAttributeValue(e,attr,&value)!=kAXErrorSuccess)return nil;
    return CFBridgingRelease(value);
}
static bool secureField(AXUIElementRef e){
    return [axGet(e,kAXRoleAttribute)isEqual:@"AXTextField"] &&
           [axGet(e,kAXSubroleAttribute)isEqual:@"AXSecureTextField"];
}
static void collect(AXUIElementRef e,NSMutableArray *nodes,int depth){
    if(depth>16 || nodes.count>1800)return;
    [nodes addObject:(__bridge id)e];
    NSArray *children=axGet(e,kAXChildrenAttribute);
    if([children isKindOfClass:NSArray.class])for(id child in children)collect((__bridge AXUIElementRef)child,nodes,depth+1);
}
static bool targetLabel(AXUIElementRef e,NSDictionary *cfg){
    if(secureField(e))return false;
    for(id attr in @[(__bridge id)kAXTitleAttribute,(__bridge id)kAXDescriptionAttribute,(__bridge id)kAXValueAttribute]){
        id s=axGet(e,(__bridge CFStringRef)attr);
        if([s isKindOfClass:NSString.class] &&
           ([s isEqual:cfg[@"Account"]] || ([cfg[@"FullName"]length] && [s isEqual:cfg[@"FullName"]])))return true;
    }
    return false;
}
static AXUIElementRef focusForPID(pid_t pid){
    AXUIElementRef system=AXUIElementCreateSystemWide();
    AXUIElementRef focused=NULL;pid_t actual=-1;
    AXUIElementCopyAttributeValue(system,kAXFocusedUIElementAttribute,(CFTypeRef *)&focused);
    CFRelease(system);
    if(focused)AXUIElementGetPid(focused,&actual);
    if(actual!=pid || !focused || !secureField(focused)){if(focused)CFRelease(focused);return NULL;}
    return focused;
}
static bool submitCredential(const void *bytes,uint32_t len){
    if(!ft_at_loginwindow() || !AXIsProcessTrusted())return false;
    NSDictionary *cfg=ft_config();pid_t loginPID=ft_root_loginwindow_pid();
    if(!cfg || loginPID<=0){fprintf(stderr,"submission cancelled: missing account config or root loginwindow process\n");return false;}
    AXUIElementRef root=AXUIElementCreateApplication(loginPID);
    AXUIElementSetMessagingTimeout(root,1.0);
    BOOL selected=NO,success=NO;
    for(int attempt=0;attempt<12 && ft_at_loginwindow();attempt++){@autoreleasepool{
        NSMutableArray *nodes=[NSMutableArray array];collect(root,nodes,0);
        AXUIElementRef password=NULL,username=NULL,label=NULL;
        bool named=false;
        for(id obj in nodes){
            AXUIElementRef e=(__bridge AXUIElementRef)obj;
            if(secureField(e))password=e;
            else if([axGet(e,kAXRoleAttribute)isEqual:@"AXTextField"])username=e;
            if(targetLabel(e,cfg)){named=true;label=e;}
        }
        if(attempt==0)fprintf(stderr,"login UI inspected; pid=%d nodes=%lu secure_field=%s account_identified=%s\n",loginPID,(unsigned long)nodes.count,password?"yes":"no",named?"yes":"no");
        if(password){
            if(username){
                if(AXUIElementSetAttributeValue(username,kAXValueAttribute,(__bridge CFStringRef)cfg[@"Account"])!=kAXErrorSuccess)break;
                named=true;
            }
            if(!named){fprintf(stderr,"match discarded: target account not identified in login UI\n");break;}
            AXUIElementSetAttributeValue(password,kAXFocusedAttribute,kCFBooleanTrue);
            AXUIElementRef focused=focusForPID(loginPID);
            bool same=focused && CFEqual(password,focused);
            if(focused)CFRelease(focused);
            Boolean settable=false;
            if(!same || AXUIElementIsAttributeSettable(password,kAXValueAttribute,&settable)!=kAXErrorSuccess || !settable){
                fprintf(stderr,"match discarded: secure login field is not writable\n");break;
            }
            NSString *secret=[[NSString alloc]initWithBytes:bytes length:len encoding:NSUTF8StringEncoding];
            if(!secret || !ft_at_loginwindow())break;
            AXError r=AXUIElementSetAttributeValue(password,kAXValueAttribute,(__bridge CFStringRef)secret);
            secret=nil;
            focused=focusForPID(loginPID);
            same=focused && CFEqual(password,focused);
            if(focused)CFRelease(focused);
            if(r!=kAXErrorSuccess || !same || !ft_at_loginwindow()){
                AXUIElementSetAttributeValue(password,kAXValueAttribute,CFSTR(""));break;
            }
            CGEventSourceRef source=CGEventSourceCreate(kCGEventSourceStateHIDSystemState);
            if(!source){AXUIElementSetAttributeValue(password,kAXValueAttribute,CFSTR(""));break;}
            CGEventRef down=CGEventCreateKeyboardEvent(source,36,true),up=CGEventCreateKeyboardEvent(source,36,false);
            if(down && up){CGEventPost(kCGHIDEventTap,down);usleep(15000);CGEventPost(kCGHIDEventTap,up);success=YES;}
            else AXUIElementSetAttributeValue(password,kAXValueAttribute,CFSTR(""));
            if(down)CFRelease(down);if(up)CFRelease(up);CFRelease(source);break;
        }
        if(label && !selected){
            AXUIElementRef candidate=(AXUIElementRef)CFRetain(label);
            for(int parent=0;parent<4;parent++){
                if(AXUIElementPerformAction(candidate,kAXPressAction)==kAXErrorSuccess){selected=YES;break;}
                id next=axGet(candidate,kAXParentAttribute);
                if(!next)break;
                CFRelease(candidate);candidate=(AXUIElementRef)CFRetain((__bridge CFTypeRef)next);
            }
            CFRelease(candidate);
        }
        usleep(200000);
    }}
    if(!success)fprintf(stderr,"login UI submission unavailable; manual password login retained\n");
    CFRelease(root);return success;
}
static bool broker(uint8_t cmd,const void *p,uint32_t n,uint8_t *code,void *out,uint32_t *outLen,uint32_t cap){
    int fd=ft_connect();if(fd<0)return false;
    bool ok=ft_send(fd,cmd,p,n) && ft_receive(fd,code,out,outLen,cap);
    close(fd);return ok;
}
static void alert(NSString *title,NSString *message){
    NSAlert *a=[NSAlert new];a.messageText=title;a.informativeText=message;[a addButtonWithTitle:@"好"];[a runModal];
}
static void permission(void){
    AXIsProcessTrustedWithOptions((__bridge CFDictionaryRef)@{(__bridge id)kAXTrustedCheckOptionPrompt:@YES});
    if(!AXIsProcessTrusted()){
        [[NSWorkspace sharedWorkspace]openURL:[NSURL URLWithString:@"x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"]];
        alert(@"允许开机指纹助手控制登录界面",@"请在「隐私与安全性 → 辅助功能」添加并开启此应用：\n\n/Library/Application Support/ASUSFingerprintLogin/ASUS指纹登录.app\n\n完成后可以关闭此窗口。原有锁屏指纹应用继续保留。");
    }
}
static void configure(void){
    NSDictionary *cfg=ft_config();
    if(!cfg || getuid()!=[cfg[@"UID"]unsignedIntValue]){alert(@"配置未完成",@"请在目标账户内运行配置助手。");return;}
    /* Read existing login-keychain item through the normal native access prompt.
     * If unavailable, ask for the account password in a secure native field. */
    NSDictionary *q=@{(__bridge id)kSecClass:(__bridge id)kSecClassGenericPassword,
                      (__bridge id)kSecAttrService:@"org.local.asus.ft9366-unlock",
                      (__bridge id)kSecAttrAccount:cfg[@"Account"],
                      (__bridge id)kSecReturnData:@YES};
    CFTypeRef existing=NULL;OSStatus s=SecItemCopyMatching((__bridge CFDictionaryRef)q,&existing);
    uint8_t secret[FT_MAX_SECRET]={0};uint32_t len=0;
    if(s==errSecSuccess && existing){
        NSData *data=(__bridge NSData *)existing;
        if(data.length>0 && data.length<sizeof(secret)){len=(uint32_t)data.length;memcpy(secret,data.bytes,len);}
    }
    if(existing)CFRelease(existing);
    if(!len){
        NSAlert *a=[NSAlert new];a.messageText=@"配置开机指纹登录";
        a.informativeText=@"输入此账户当前的登录密码。密码会经本机受保护连接交给系统服务验证，并按已授权的设置存入系统钥匙串。";
        NSSecureTextField *field=[[NSSecureTextField alloc]initWithFrame:NSMakeRect(0,0,300,26)];
        a.accessoryView=field;[a addButtonWithTitle:@"保存"];[a addButtonWithTitle:@"取消"];
        [a.window setInitialFirstResponder:field];
        if([a runModal]!=NSAlertFirstButtonReturn)return;
        NSString *pw=field.stringValue;
        if([pw lengthOfBytesUsingEncoding:NSUTF8StringEncoding]<sizeof(secret) &&
           [pw getCString:(char *)secret maxLength:sizeof(secret) encoding:NSUTF8StringEncoding])len=(uint32_t)strlen((char *)secret);
        field.stringValue=@"";pw=nil;
    }
    uint8_t code=FT_ERROR;uint8_t response[512]={0};uint32_t n=0;
    bool ok=len && broker(FT_STORE,secret,len,&code,response,&n,sizeof(response)-1);
    ft_wipe(secret,sizeof(secret));
    if(!ok || code!=FT_OK){
        NSString *detail=ok ? [[NSString alloc]initWithBytes:response length:n encoding:NSUTF8StringEncoding]:@"系统服务未连接，或未输入有效密码。";
        alert(@"配置未完成",detail ?: @"系统服务返回错误。");return;
    }
    alert(@"开机指纹凭据已配置",@"账户密码已验证，系统钥匙串和受保护的指纹模板已配置。下一步检查辅助功能权限；完成后需在重启的登录界面实测。");
    permission();
}
static void startPreloginWorker(void){
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY,0),^{
        fprintf(stderr,"loginwindow agent 1.0.2 started without AppKit initialization; accessibility=%s prelogin=%s\n",AXIsProcessTrusted()?"yes":"no",ft_at_loginwindow()?"yes":"no");
        int checks=0;
        while(1){@autoreleasepool{
            if(!ft_at_loginwindow()){
                /* Allow launchd's early session startup to reach the console. */
                if(ft_console_uid()>=500 && ft_console_uid()!=(uid_t)-1)break;
                sleep(1);continue;
            }
            if(!AXIsProcessTrusted()){
                if(checks++%30==0)fprintf(stderr,"waiting for accessibility permission\n");
                sleep(1);continue;
            }
            uint8_t secret[FT_MAX_SECRET]={0},code=FT_ERROR;uint32_t len=0;
            bool ok=broker(FT_VERIFY,NULL,0,&code,secret,&len,sizeof(secret)-1);
            if(ok && code==FT_OK && len && ft_at_loginwindow()){
                __block bool submitted=false;
                uint8_t *secretBytes=secret;
                dispatch_sync(dispatch_get_main_queue(),^{submitted=submitCredential(secretBytes,len);});
                fprintf(stderr,"fingerprint login submission=%s\n",submitted?"yes":"no");
                ft_wipe(secret,sizeof(secret));
                /* Suppress repeated attempts while loginwindow processes login. */
                for(int i=0;i<10 && ft_at_loginwindow();i++)sleep(1);
            }else{
                /* A successful response can contain a password even when a
                 * session transition invalidates it. Never log FT_OK payloads. */
                if(!ok)fprintf(stderr,"broker connection unavailable\n");
                else if(code!=FT_OK)fprintf(stderr,"broker response code=%u: %.*s\n",code,(int)len,secret);
                ft_wipe(secret,sizeof(secret));sleep(2);
            }
        }}
        fprintf(stderr,"user session active; prelogin agent exiting\n");
        exit(0);
    });
}
int main(int argc,const char **argv){@autoreleasepool{
    struct rlimit noCore={0,0};setrlimit(RLIMIT_CORE,&noCore);signal(SIGPIPE,SIG_IGN);
    NSString *mode=argc>1 ? @(argv[1]):@"--configure";
    if([mode isEqual:@"--check"]){
        uint8_t msg[512]={0},code=FT_ERROR;uint32_t len=0;
        bool ok=broker(FT_STATUS,NULL,0,&code,msg,&len,sizeof(msg)-1);
        printf("accessibility=%s uid=%u daemon=%s %.*s\n",AXIsProcessTrusted()?"yes":"no",getuid(),ok && code==FT_OK?"yes":"no",(int)len,msg);
        return ok && code==FT_OK ? 0:1;
    }
    if([mode isEqual:@"--prelogin"]){
        if(geteuid()!=0)return 2;
        setvbuf(stderr,NULL,_IONBF,0);
        startPreloginWorker();dispatch_main();
    }
    [NSApplication sharedApplication];[NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
    [NSApp finishLaunching];
    if([mode isEqual:@"--configure"]){[NSApp activateIgnoringOtherApps:YES];configure();return 0;}
    if([mode isEqual:@"--permission"]){[NSApp activateIgnoringOtherApps:YES];permission();return 0;}
    return 2;
}}
