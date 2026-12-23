/* Discover the real, Apple-signed login UI host. Never type a secret into a
 * global event stream or a non-secure/unverified field. No UI values in logs. */
#import <Cocoa/Cocoa.h>
#import <ApplicationServices/ApplicationServices.h>
#import <Security/Security.h>
#import "prelogin.h"
#include "login_state.h"
#include "login_ui.h"
#include <libproc.h>
#include <sys/proc_info.h>
#include <pwd.h>
#include <assert.h>
#include <unistd.h>

static id readAttribute(AXUIElementRef e,CFStringRef attr,AXError *status){
    CFTypeRef value=NULL;
    *status=AXUIElementCopyAttributeValue(e,attr,&value);
    id result=CFBridgingRelease(value);
    return *status==kAXErrorSuccess ? result : nil;
}
static id get(AXUIElementRef e,CFStringRef attr){
    AXError status;
    return readAttribute(e,attr,&status);
}
static bool secureRole(id role,id subrole){
    return [role isEqual:@"AXTextField"] && [subrole isEqual:@"AXSecureTextField"];
}
static bool elementHasPID(id object,pid_t pid){
    if(!object || CFGetTypeID((__bridge CFTypeRef)object)!=AXUIElementGetTypeID())return false;
    pid_t actual=0;
    return AXUIElementGetPid((__bridge AXUIElementRef)object,&actual)==kAXErrorSuccess && actual==pid;
}
typedef id (^Reader)(id node,NSString *attribute);
static void walk(id node,Reader read,NSMutableArray *out,NSMutableSet *seen,int depth){
    if(!node || depth>16 || out.count>=500 || [seen containsObject:node])return;
    [seen addObject:node];[out addObject:node];
    id children=read(node,@"AXChildren");
    if([children isKindOfClass:NSArray.class])for(id child in children)walk(child,read,out,seen,depth+1);
    /* AXApplication is not required to expose windows via AXChildren. */
    if([read(node,@"AXRole")isEqual:@"AXApplication"]){
        id windows=read(node,@"AXWindows");
        if([windows isKindOfClass:NSArray.class])for(id window in windows)walk(window,read,out,seen,depth+1);
        for(NSString *attr in @[@"AXFocusedWindow",@"AXMainWindow"]){
            id window=read(node,attr);if(window)walk(window,read,out,seen,depth+1);
        }
    }
}
#ifndef FT_UI_DIAGNOSTICS
static const char securityAgentExecutable[]="/System/Library/Frameworks/Security.framework/Versions/A/MachServices/SecurityAgent.bundle/Contents/MacOS/SecurityAgent";
#endif
static bool pathAllowed(const char *path,uid_t uid,uid_t securityUID){
    if(uid!=0 && (securityUID==(uid_t)-1 || uid!=securityUID))return false;
    const char *login="/System/Library/CoreServices/loginwindow.app/Contents/";
    const char *security="/System/Library/Frameworks/Security.framework/Versions/A/MachServices/SecurityAgent.bundle/Contents/";
    return !strncmp(path,login,strlen(login)) || !strncmp(path,security,strlen(security));
}
static bool trustedHost(pid_t pid){
    struct proc_bsdinfo info={0};char path[PROC_PIDPATHINFO_MAXSIZE]={0};
    if(pid<=0 || proc_pidinfo(pid,PROC_PIDTBSDINFO,0,&info,sizeof(info))!=sizeof(info) || proc_pidpath(pid,path,sizeof(path))<=0)return false;
    struct passwd *pw=getpwnam("_securityagent");uid_t securityUID=pw?pw->pw_uid:(uid_t)-1;
    if(!pathAllowed(path,info.pbi_uid,securityUID))return false;
    SecCodeRef code=NULL;SecRequirementRef requirement=NULL;
    NSDictionary *attributes=@{(__bridge id)kSecGuestAttributePid:@(pid)};
    OSStatus s=SecCodeCopyGuestWithAttributes(NULL,(__bridge CFDictionaryRef)attributes,kSecCSDefaultFlags,&code);
    if(s==errSecSuccess)s=SecRequirementCreateWithString(CFSTR("anchor apple"),kSecCSDefaultFlags,&requirement);
    if(s==errSecSuccess)s=SecCodeCheckValidity(code,kSecCSDefaultFlags,requirement);
    if(code)CFRelease(code);if(requirement)CFRelease(requirement);
    return s==errSecSuccess;
}
static bool isTargetName(id value,NSDictionary *cfg){
    return [value isKindOfClass:NSString.class] &&
           ([value isEqual:cfg[@"Account"]] || ([cfg[@"FullName"]length] && [value isEqual:cfg[@"FullName"]]));
}
static bool targetLabel(AXUIElementRef e,id role,id subrole,NSDictionary *cfg){
    if(secureRole(role,subrole))return false;
    if(isTargetName(get(e,kAXTitleAttribute),cfg) || isTargetName(get(e,kAXDescriptionAttribute),cfg))return true;
    /* Text fields, unknown roles, and editable labels must never provide AXValue. */
    if([role isEqual:@"AXStaticText"] && ![subrole isEqual:@"AXSecureTextField"]){
        Boolean writable=true;
        if(AXUIElementIsAttributeSettable(e,kAXValueAttribute,&writable)==kAXErrorSuccess && !writable)
            return isTargetName(get(e,kAXValueAttribute),cfg);
    }
    return false;
}
#ifdef FT_UI_DIAGNOSTICS
static bool loginButton(AXUIElementRef e,id role){
    if(![role isEqual:@"AXButton"])return false;
    for(id attr in @[(__bridge id)kAXTitleAttribute,(__bridge id)kAXDescriptionAttribute]){
        id value=get(e,(__bridge CFStringRef)attr);
        if([value isKindOfClass:NSString.class] &&
           [@[@"登录",@"登入",@"Log In",@"Log in",@"Login",@"Sign In",@"Sign in"]containsObject:value])return true;
    }
    return false;
}
#endif
static AXUIElementRef focused(pid_t *pid,AXError *error){
    AXUIElementRef system=AXUIElementCreateSystemWide();
    id field=readAttribute(system,kAXFocusedUIElementAttribute,error);
    CFRelease(system);
    *pid=0;
    if(!field || CFGetTypeID((__bridge CFTypeRef)field)!=AXUIElementGetTypeID())return NULL;
    AXUIElementRef element=(__bridge AXUIElementRef)field;
    if(AXUIElementGetPid(element,pid)!=kAXErrorSuccess)*pid=0;
    return (AXUIElementRef)CFRetain(element);
}
static NSArray *hosts(pid_t focusPID,pid_t rootPID){
    NSMutableOrderedSet *pids=[NSMutableOrderedSet orderedSet];
    if(focusPID>0)[pids addObject:@(focusPID)];if(rootPID>0)[pids addObject:@(rootPID)];
    int bytes=proc_listpids(PROC_ALL_PIDS,0,NULL,0);
    if(bytes>0){
        int capacity=bytes+1024;pid_t *all=calloc(1,(size_t)capacity);
        if(all){int used=proc_listpids(PROC_ALL_PIDS,0,all,capacity);
            for(int i=0;i<used/(int)sizeof(pid_t);i++){
                char path[PROC_PIDPATHINFO_MAXSIZE]={0};
                if(all[i]>0 && proc_pidpath(all[i],path,sizeof(path))>0 &&
                   (strstr(path,"/SecurityAgent.bundle/Contents/") || strstr(path,"/loginwindow.app/Contents/")))[pids addObject:@(all[i])];
            }free(all);
        }
    }
    NSMutableArray *valid=[NSMutableArray array];
    for(NSNumber *number in pids)if(trustedHost(number.intValue)){[valid addObject:number];if(valid.count>=8)break;}
    return valid;
}
static Reader hostReader(pid_t pid){
    return ^id(id node,NSString *attr){
        if(!elementHasPID(node,pid))return nil;
        return get((__bridge AXUIElementRef)node,(__bridge CFStringRef)attr);
    };
}
#ifdef FT_UI_DIAGNOSTICS
static NSArray *nodesFor(pid_t pid,AXUIElementRef focus){
    AXUIElementRef app=AXUIElementCreateApplication(pid);AXUIElementSetMessagingTimeout(app,.25);
    NSMutableArray *nodes=[NSMutableArray array];NSMutableSet *seen=[NSMutableSet set];
    Reader read=hostReader(pid);
    walk((__bridge id)app,read,nodes,seen,0);
    if(focus){
        pid_t actual=0;AXUIElementGetPid(focus,&actual);
        if(actual==pid){
            id window=get(focus,kAXWindowAttribute);
            if(window)walk(window,read,nodes,seen,0);
            /* Some hosts expose only the focused control and its parents. */
            id current=(__bridge id)focus;
            for(int i=0;i<10 && elementHasPID(current,pid);i++){
                walk(current,read,nodes,seen,0);current=read(current,@"AXParent");
            }
        }
    }
    CFRelease(app);
    return [nodes filteredArrayUsingPredicate:[NSPredicate predicateWithBlock:^BOOL(id node,NSDictionary *bindings){
        (void)bindings;
        return elementHasPID(node,pid);
    }]];
}

static const char *firstFormRejection(int secureCount,int textCount,bool alternativeHost,bool login,bool account){
    if(secureCount==0)return "secure_field_missing";
    if(secureCount!=1)return "multiple_secure_fields";
    if(textCount>1)return "multiple_text_fields";
    if(alternativeHost && !login)return "login_action_unrecognized";
    if(!account && !textCount)return "target_account_unrecognized";
    return "none";
}

#endif

#ifndef FT_UI_DIAGNOSTICS
static bool securityAgent(pid_t pid){
    char path[PROC_PIDPATHINFO_MAXSIZE]={0};
    return proc_pidpath(pid,path,sizeof(path))>0 && !strcmp(path,securityAgentExecutable) && trustedHost(pid);
}

static NSDictionary *loginNames(NSDictionary *config){
    NSString *account=config[@"Account"],*fullName=config[@"FullName"];
    if(![account isKindOfClass:NSString.class] || !account.length)return nil;
    struct passwd *user=getpwnam(account.UTF8String);
    uid_t uid=[config[@"UID"]unsignedIntValue];
    if(!user || uid<500 || user->pw_uid!=uid)return nil;
    bool shortNameUnique=true;
    bool fullNameUnique=[fullName isKindOfClass:NSString.class] && fullName.length &&
                        user->pw_gecos && !strcmp(user->pw_gecos,fullName.UTF8String);
    setpwent();
    for(struct passwd *other=getpwent();other;other=getpwent()){
        if(other->pw_uid==uid && !strcmp(other->pw_name,account.UTF8String))continue;
        NSString *name=other->pw_name ? @(other->pw_name) : nil;
        NSString *display=other->pw_gecos ? @(other->pw_gecos) : nil;
        if([name isEqual:account] || [display isEqual:account])shortNameUnique=false;
        if([name isEqual:fullName] || [display isEqual:fullName])fullNameUnique=false;
    }
    endpwent();
    NSMutableDictionary *names=[NSMutableDictionary dictionary];
    if(shortNameUnique)names[@"Account"]=account;
    if(fullNameUnique)names[@"FullName"]=fullName;
    return names.count ? names : nil;
}

static const char *inspectForm(id app,Reader read,id *labelOut,id *passwordOut){
    if(![read(app,@"AXRole")isEqual:@"AXApplication"] ||
       ![read(app,@"AXFrontmost")isEqual:@YES] || ![read(app,@"AXHidden")isEqual:@NO])
        return "app_not_frontmost";
    id window=read(app,@"AXFocusedWindow");
    id windows=read(app,@"AXWindows");
    if(!window || ![windows isKindOfClass:NSArray.class] || [windows count]!=1 ||
       ![[windows firstObject]isEqual:window] || ![read(app,@"AXMainWindow")isEqual:window] ||
       ![read(window,@"AXParent")isEqual:app] || ![read(window,@"AXRole")isEqual:@"AXWindow"] ||
       ![read(window,@"AXIdentifier")isEqual:@"login"] || ![read(window,@"AXMain")isEqual:@YES] ||
       ![read(window,@"AXMinimized")isEqual:@NO] || ![read(window,@"AXModal")isEqual:@NO])
        return "login_window_unverified";

    id children=read(window,@"AXChildren");
    if(![children isKindOfClass:NSArray.class] || [children count]>64)return "form_tree_unavailable";
    id label=nil,password=nil;
    for(id child in children){
        id role=read(child,@"AXRole");
        if(!role)return "form_child_unverified";
        if([role isEqual:@"AXTextField"]){
            if(password || !secureRole(role,read(child,@"AXSubrole")) ||
               ![read(child,@"AXIdentifier")isEqual:@"UserPasswordTextField"])
                return "unexpected_login_text_field";
            password=child;
        }
        if([read(child,@"AXIdentifier")isEqual:@"FocusedUser"]){
            if(label || ![role isEqual:@"AXStaticText"])return "account_label_ambiguous";
            label=child;
        }
    }
    if(!password)return "secure_field_missing";
    if(!label)return "account_label_missing";
    if(![read(password,@"AXWindow")isEqual:window] || ![read(password,@"AXParent")isEqual:window] ||
       ![read(label,@"AXWindow")isEqual:window] || ![read(label,@"AXParent")isEqual:window])
        return "form_elements_not_in_same_window";
    if(![read(password,@"AXEnabled")isEqual:@YES] || ![read(password,@"AXFocused")isEqual:@YES] ||
       ![read(app,@"AXFocusedUIElement")isEqual:password])
        return "secure_field_not_focused";
    *labelOut=label;
    *passwordOut=password;
    return NULL;
}

static id checkedPassword(pid_t pid,id app,Reader read,NSDictionary *names,AXError *globalStatus){
    id label=nil,password=nil;
    const char *rejection=inspectForm(app,read,&label,&password);
    if(!rejection && !targetLabel((__bridge AXUIElementRef)label,@"AXStaticText",
                                  read(label,@"AXSubrole"),names))rejection="target_account_unrecognized";
    if(rejection){
        fprintf(stderr,"login UI rejected; pid=%d gate=%s\n",pid,rejection);
        return nil;
    }

    AXUIElementRef field=(__bridge AXUIElementRef)password;
    pid_t globalPID=0;
    AXUIElementRef global=focused(&globalPID,globalStatus);
    bool globalCompatible=*globalStatus==kAXErrorCannotComplete ||
                          (*globalStatus==kAXErrorSuccess && global && globalPID==pid && CFEqual(global,field));
    if(global)CFRelease(global);
    if(!globalCompatible){
        fprintf(stderr,"login UI rejected; pid=%d gate=global_focus_conflict status=%d\n",pid,*globalStatus);
        return nil;
    }

    CFArrayRef actions=NULL;
    AXError actionStatus=AXUIElementCopyActionNames(field,&actions);
    NSArray *namesOfActions=CFBridgingRelease(actions);
    Boolean writable=false;
    AXError valueStatus=AXUIElementIsAttributeSettable(field,kAXValueAttribute,&writable);
    if(actionStatus!=kAXErrorSuccess || ![namesOfActions containsObject:(__bridge id)kAXConfirmAction] ||
       valueStatus!=kAXErrorSuccess || !writable){
        fprintf(stderr,"login UI rejected; pid=%d gate=field_not_writable_or_confirmable action_status=%d value_status=%d writable=%d\n",
                pid,actionStatus,valueStatus,writable);
        return nil;
    }
    if(!ft_at_loginwindow() || !AXIsProcessTrusted() || !securityAgent(pid)){
        fprintf(stderr,"login UI rejected; pid=%d gate=session_or_host_changed\n",pid);
        return nil;
    }
    return password;
}

static void clearWrittenPassword(id password,Reader read){
    if(!ft_at_loginwindow() || !secureRole(read(password,@"AXRole"),read(password,@"AXSubrole")) ||
       ![read(password,@"AXIdentifier")isEqual:@"UserPasswordTextField"])return;
    AXError status=AXUIElementSetAttributeValue((__bridge AXUIElementRef)password,kAXValueAttribute,CFSTR(""));
    fprintf(stderr,"login UI clear status=%d\n",status);
}

bool ft_login_submit(const void *bytes,uint32_t len){
    if(!ft_at_loginwindow() || !AXIsProcessTrusted())return false;
    NSDictionary *names=loginNames(ft_config());
    if(!names){
        fprintf(stderr,"login UI rejected; gate=account_config_unverified\n");
        return false;
    }
    NSArray *pids=hosts(0,ft_root_loginwindow_pid());
    for(NSNumber *number in pids){
        pid_t pid=number.intValue;
        if(!securityAgent(pid))continue;
        id app=CFBridgingRelease(AXUIElementCreateApplication(pid));
        AXUIElementSetMessagingTimeout((__bridge AXUIElementRef)app,.25);
        Reader read=hostReader(pid);
        AXError globalStatus;
        id password=checkedPassword(pid,app,read,names,&globalStatus);
        if(!password)continue;
        NSString *secret=[[NSString alloc]initWithBytes:bytes length:len encoding:NSUTF8StringEncoding];
        if(!secret.length)return false;
        AXUIElementRef field=(__bridge AXUIElementRef)password;
        AXError valueStatus=AXUIElementSetAttributeValue(field,kAXValueAttribute,(__bridge CFStringRef)secret);
        secret=nil;
        fprintf(stderr,"login UI password write; pid=%d status=%d global_focus_status=%d\n",pid,valueStatus,globalStatus);
        if(valueStatus!=kAXErrorSuccess){
            if(valueStatus==kAXErrorCannotComplete && securityAgent(pid))clearWrittenPassword(password,read);
            return false;
        }
        id checked=checkedPassword(pid,app,read,names,&globalStatus);
        if(![checked isEqual:password]){
            if(securityAgent(pid))clearWrittenPassword(password,read);
            fprintf(stderr,"login UI rejected; pid=%d gate=form_changed_after_write\n",pid);
            return false;
        }
        AXError confirm=AXUIElementPerformAction(field,kAXConfirmAction);
        fprintf(stderr,"login UI AXConfirm; pid=%d status=%d\n",pid,confirm);
        /* A timeout can mean the system started handling the action. */
        if(confirm!=kAXErrorSuccess && confirm!=kAXErrorCannotComplete && securityAgent(pid))clearWrittenPassword(password,read);
        return confirm==kAXErrorSuccess;
    }
    fprintf(stderr,"login UI rejected; gate=no_verified_focused_login_form\n");
    return false;
}
#else
static void logDiagnostic(const char *record,NSDictionary *metadata){
    NSData *json=[NSJSONSerialization dataWithJSONObject:metadata options:NSJSONWritingSortedKeys error:NULL];
    if(json)fprintf(stderr,"login UI diagnostic %s %.*s\n",record,(int)json.length,(const char *)json.bytes);
}

static id metadataText(id value){
    if(![value isKindOfClass:NSString.class])return NSNull.null;
    NSString *s=value;
    if(s.length<=160)return s;
    return NSNull.null;
}

static id nodeIndex(NSArray *nodes,id node,pid_t pid){
    if(!elementHasPID(node,pid))return NSNull.null;
    NSUInteger index=[nodes indexOfObject:node];
    return index==NSNotFound ? NSNull.null : @(index);
}

static void recordLink(NSMutableDictionary *row,NSString *key,AXUIElementRef element,CFStringRef attribute,NSArray *nodes,pid_t pid){
    AXError status;
    id related=readAttribute(element,attribute,&status);
    row[key]=nodeIndex(nodes,related,pid);
    row[[key stringByAppendingString:@"_status"]]=@(status);
    row[[key stringByAppendingString:@"_same_pid"]]=@(elementHasPID(related,pid));
}

static void recordFlag(NSMutableDictionary *row,NSString *key,AXUIElementRef element,CFStringRef attribute){
    AXError status;
    id value=readAttribute(element,attribute,&status);
    row[key]=value && CFGetTypeID((__bridge CFTypeRef)value)==CFBooleanGetTypeID() ? value : NSNull.null;
    row[[key stringByAppendingString:@"_status"]]=@(status);
}

static void diagnoseHost(pid_t pid,pid_t rootPID,AXUIElementRef globalFocus,AXError globalStatus,NSDictionary *cfg){
    AXUIElementRef app=AXUIElementCreateApplication(pid);
    AXUIElementSetMessagingTimeout(app,.25);
    AXError appFocusStatus,childrenStatus,windowsStatus;
    id appFocus=readAttribute(app,kAXFocusedUIElementAttribute,&appFocusStatus);
    id children=readAttribute(app,kAXChildrenAttribute,&childrenStatus);
    id windows=readAttribute(app,kAXWindowsAttribute,&windowsStatus);
    AXUIElementRef seed=elementHasPID(appFocus,pid) ? (__bridge AXUIElementRef)appFocus : globalFocus;
    NSArray *nodes=nodesFor(pid,seed);
    char path[PROC_PIDPATHINFO_MAXSIZE]={0};
    proc_pidpath(pid,path,sizeof(path));
    NSMutableDictionary *host=[@{@"pid":@(pid),@"path":@(path),@"root_loginwindow":@(pid==rootPID),
        @"nodes":@(nodes.count),@"children_status":@(childrenStatus),@"windows_status":@(windowsStatus),
        @"children_count":[children isKindOfClass:NSArray.class] ? @([children count]) : NSNull.null,
        @"windows_count":[windows isKindOfClass:NSArray.class] ? @([windows count]) : NSNull.null,
        @"global_focus":nodeIndex(nodes,(__bridge id)globalFocus,pid),@"global_focus_status":@(globalStatus),
        @"app_focus":nodeIndex(nodes,appFocus,pid),@"app_focus_status":@(appFocusStatus),
        @"app_focus_same_pid":@(elementHasPID(appFocus,pid))} mutableCopy];
    recordLink(host,@"focused_window",app,kAXFocusedWindowAttribute,nodes,pid);
    recordLink(host,@"main_window",app,kAXMainWindowAttribute,nodes,pid);
    recordFlag(host,@"frontmost",app,kAXFrontmostAttribute);
    recordFlag(host,@"hidden",app,kAXHiddenAttribute);
    CFRelease(app);
    logDiagnostic("host",host);

    int secureCount=0,textCount=0,loginCount=0,loginPressCount=0,accountCount=0,accountPressCount=0;
    AXUIElementRef password=NULL;
    bool passwordWritable=false,usernameWritable=false;
    for(NSUInteger index=0;index<nodes.count && ft_at_loginwindow();index++){@autoreleasepool{
        AXUIElementRef element=(__bridge AXUIElementRef)nodes[index];
        AXError roleStatus,subroleStatus,identifierStatus;
        id role=readAttribute(element,kAXRoleAttribute,&roleStatus);
        id subrole=readAttribute(element,kAXSubroleAttribute,&subroleStatus);
        id identifier=readAttribute(element,kAXIdentifierAttribute,&identifierStatus);
        bool secure=secureRole(role,subrole);
        bool text=[role isEqual:@"AXTextField"] && !secure;
        bool named=targetLabel(element,role,subrole,cfg);
        bool login=loginButton(element,role);
        secureCount+=secure;
        textCount+=text;
        accountCount+=named;
        loginCount+=login;
        CFArrayRef names=NULL;
        AXError actionsStatus=AXUIElementCopyActionNames(element,&names);
        NSMutableArray *actions=[NSMutableArray array];
        for(id name in (NSArray *)CFBridgingRelease(names)){
            id token=metadataText(name);
            if(token!=NSNull.null && actions.count<32)[actions addObject:token];
        }
        bool press=actionsStatus==kAXErrorSuccess && [actions containsObject:@"AXPress"];
        accountPressCount+=named && press;
        loginPressCount+=login && press;
        NSMutableDictionary *row=[@{@"pid":@(pid),@"index":@(index),
            @"role":metadataText(role),@"role_status":@(roleStatus),
            @"subrole":metadataText(subrole),@"subrole_status":@(subroleStatus),
            @"identifier":metadataText(identifier),@"identifier_status":@(identifierStatus),
            @"actions":actions,@"actions_status":@(actionsStatus),@"press":@(press),
            @"secure_field":@(secure),@"text_field":@(text),@"target_label":@(named),@"login_button":@(login)} mutableCopy];
        recordLink(row,@"parent",element,kAXParentAttribute,nodes,pid);
        recordLink(row,@"window",element,kAXWindowAttribute,nodes,pid);
        if([role isEqual:@"AXWindow"]){
            recordLink(row,@"window_focus",element,kAXFocusedUIElementAttribute,nodes,pid);
            recordLink(row,@"default_button",element,kAXDefaultButtonAttribute,nodes,pid);
            recordFlag(row,@"main",element,kAXMainAttribute);
            recordFlag(row,@"minimized",element,kAXMinimizedAttribute);
            recordFlag(row,@"modal",element,kAXModalAttribute);
        }
        if(secure || text){
            Boolean writable=false;
            AXError status=AXUIElementIsAttributeSettable(element,kAXValueAttribute,&writable);
            bool canSet=status==kAXErrorSuccess && writable;
            row[@"value_settable"]=@(canSet);
            row[@"value_settable_status"]=@(status);
            recordFlag(row,@"focused",element,kAXFocusedAttribute);
            if(secure){password=element;passwordWritable=canSet;}
            if(text)usernameWritable=canSet;
        }
        if(secure || text || named || [role isEqual:@"AXButton"])recordFlag(row,@"enabled",element,kAXEnabledAttribute);
        if(named)recordFlag(row,@"selected",element,kAXSelectedAttribute);
        logDiagnostic("node",row);
    }}
    const char *gate=firstFormRejection(secureCount,textCount,pid!=rootPID,loginCount>0,accountCount>0);
    bool prelogin=ft_at_loginwindow();
    bool uniquePassword=secureCount==1;
    bool globalPassword=uniquePassword && globalFocus && CFEqual(globalFocus,password);
    bool appPassword=uniquePassword && elementHasPID(appFocus,pid) && CFEqual((__bridge CFTypeRef)appFocus,password);
    logDiagnostic("gates",@{@"pid":@(pid),@"prelogin":@(prelogin),@"secure_fields":@(secureCount),
        @"text_fields":@(textCount),@"login_buttons":@(loginCount),@"pressable_login_buttons":@(loginPressCount),
        @"target_labels":@(accountCount),@"pressable_target_labels":@(accountPressCount),
        @"first_form_rejection":@(prelogin ? gate : "session_changed"),@"global_focus_is_password":@(globalPassword),
        @"app_focus_is_password":@(appPassword),@"password_settable":uniquePassword ? @(passwordWritable) : NSNull.null,
        @"username_settable":textCount==1 ? @(usernameWritable) : NSNull.null,
        @"focus_write_attempted":@NO,@"username_write_attempted":@NO,@"password_write_attempted":@NO,@"submission_attempted":@NO});
}

void ft_login_diagnose(void){
    bool prelogin=ft_at_loginwindow(),accessibility=AXIsProcessTrusted();
    NSDictionary *cfg=ft_config();
    pid_t rootPID=ft_root_loginwindow_pid();
    if(!prelogin || !accessibility || !cfg || rootPID<=0){
        logDiagnostic("unavailable",@{@"prelogin":@(prelogin),@"accessibility":@(accessibility),
            @"config_present":@(cfg!=nil),@"root_pid":@(rootPID)});
        return;
    }
    pid_t focusPID=0;
    AXError focusStatus;
    AXUIElementRef f=focused(&focusPID,&focusStatus);
    NSArray *pids=hosts(focusPID,rootPID);
    logDiagnostic("begin",@{@"unix_time":@([NSDate date].timeIntervalSince1970),@"agent_pid":@(getpid()),
        @"root_pid":@(rootPID),@"trusted_hosts":@(pids.count),@"global_focus_pid":@(focusPID),@"global_focus_status":@(focusStatus)});
    for(NSNumber *host in pids){
        if(!ft_at_loginwindow())break;
        if(trustedHost(host.intValue))diagnoseHost(host.intValue,rootPID,f,focusStatus,cfg);
    }
    if(f)CFRelease(f);
    fprintf(stderr,"login UI diagnostic end; login submission not attempted\n");
}
#endif

@interface FixtureNode:NSObject
@property(strong) NSDictionary *attributes;
@end
@implementation FixtureNode
@end
static void testSourcePerform(void *info){(void)info;}
int ft_login_ui_selftest(void){@autoreleasepool{
    const char *login="/System/Library/CoreServices/loginwindow.app/Contents/MacOS/loginwindow";
    const char *security="/System/Library/Frameworks/Security.framework/Versions/A/MachServices/SecurityAgent.bundle/Contents/MacOS/SecurityAgent";
    assert(pathAllowed(login,0,92));assert(pathAllowed(security,92,92));
    assert(!pathAllowed(login,501,92));assert(!pathAllowed(security,501,92));
    assert(!pathAllowed("/Users/a123456/SecurityAgent",0,92));
    assert(!pathAllowed("/System/Library/CoreServices/loginwindow.app.fake/Contents/MacOS/loginwindow",0,92));
    assert(!pathAllowed("/System/Library/CoreServices/Other.app/Contents/MacOS/Other",0,92));
#ifdef FT_UI_DIAGNOSTICS
    assert(!strcmp(firstFormRejection(0,2,true,false,false),"secure_field_missing"));
    assert(!strcmp(firstFormRejection(2,2,true,false,false),"multiple_secure_fields"));
    assert(!strcmp(firstFormRejection(1,2,true,false,false),"multiple_text_fields"));
    assert(!strcmp(firstFormRejection(1,0,true,false,false),"login_action_unrecognized"));
    assert(!strcmp(firstFormRejection(1,0,true,true,false),"target_account_unrecognized"));
    assert(!strcmp(firstFormRejection(1,0,true,true,true),"none"));
    assert(!strcmp(firstFormRejection(1,1,true,true,false),"none"));
#endif
    FixtureNode *root=[FixtureNode new],*window=[FixtureNode new],*field=[FixtureNode new],*label=[FixtureNode new];
    root.attributes=@{@"AXRole":@"AXApplication",@"AXWindows":@[window],@"AXFocusedWindow":window};
    window.attributes=@{@"AXRole":@"AXWindow",@"AXChildren":@[field,label]};
    field.attributes=@{@"AXRole":@"AXTextField",@"AXSubrole":@"AXSecureTextField",@"AXValue":@"synthetic-do-not-read"};
    label.attributes=@{@"AXRole":@"AXStaticText",@"AXChildren":@[root]};
    Reader read=^id(id node,NSString *attr){assert(![attr isEqual:@"AXValue"]);return [(FixtureNode *)node attributes][attr];};
    NSMutableArray *nodes=[NSMutableArray array];NSMutableSet *seen=[NSMutableSet set];walk(root,read,nodes,seen,0);
    assert(nodes.count==4 && [nodes containsObject:field]);
    root.attributes=@{@"AXRole":@"AXApplication",@"AXChildren":@[window],@"AXWindows":@[window]};
    [nodes removeAllObjects];[seen removeAllObjects];walk(root,read,nodes,seen,0);assert(nodes.count==4);
#ifndef FT_UI_DIAGNOSTICS
    root.attributes=@{@"AXRole":@"AXApplication",@"AXFrontmost":@YES,@"AXHidden":@NO,
        @"AXWindows":@[window],@"AXFocusedWindow":window,@"AXMainWindow":window,@"AXFocusedUIElement":field};
    window.attributes=@{@"AXRole":@"AXWindow",@"AXIdentifier":@"login",@"AXParent":root,@"AXMain":@YES,
        @"AXMinimized":@NO,@"AXModal":@NO,@"AXChildren":@[label,field]};
    field.attributes=@{@"AXRole":@"AXTextField",@"AXSubrole":@"AXSecureTextField",@"AXIdentifier":@"UserPasswordTextField",
        @"AXWindow":window,@"AXParent":window,@"AXEnabled":@YES,@"AXFocused":@YES};
    label.attributes=@{@"AXRole":@"AXStaticText",@"AXIdentifier":@"FocusedUser",@"AXWindow":window,@"AXParent":window};
    id accountLabel=nil,verifiedField=nil;
    assert(inspectForm(root,read,&accountLabel,&verifiedField)==NULL && accountLabel==label && verifiedField==field);
    NSMutableDictionary *changed=[root.attributes mutableCopy];
    changed[@"AXFocusedUIElement"]=label;root.attributes=changed;
    assert(!strcmp(inspectForm(root,read,&accountLabel,&verifiedField),"secure_field_not_focused"));
    changed[@"AXFocusedUIElement"]=field;changed[@"AXFrontmost"]=@NO;
    assert(!strcmp(inspectForm(root,read,&accountLabel,&verifiedField),"app_not_frontmost"));
    changed[@"AXFrontmost"]=@YES;
    changed=[field.attributes mutableCopy];changed[@"AXWindow"]=root;field.attributes=changed;
    assert(!strcmp(inspectForm(root,read,&accountLabel,&verifiedField),"form_elements_not_in_same_window"));
    changed[@"AXWindow"]=window;changed[@"AXSubrole"]=@"AXUnknown";
    assert(!strcmp(inspectForm(root,read,&accountLabel,&verifiedField),"unexpected_login_text_field"));
#endif
    root.attributes=@{};label.attributes=@{};window.attributes=@{};field.attributes=@{};
    CFRunLoopSourceContext context={0};context.perform=testSourcePerform;
    CFRunLoopSourceRef source=CFRunLoopSourceCreate(NULL,0,&context);assert(source);
    CFRunLoopAddSource(CFRunLoopGetMain(),source,kCFRunLoopDefaultMode);
    __block bool serviced=false;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY,0),^{
        dispatch_sync(dispatch_get_main_queue(),^{serviced=[NSThread isMainThread];CFRunLoopStop(CFRunLoopGetMain());});
    });
    CFRunLoopRunInMode(kCFRunLoopDefaultMode,3,false);
    assert(serviced);CFRunLoopSourceInvalidate(source);CFRelease(source);
#ifdef FT_UI_DIAGNOSTICS
    puts("PASS: AX traversal, bounded cycles, no AXValue during traversal, trusted host paths/UIDs, and first form rejection order.");
#else
    puts("PASS: trusted host paths/UIDs, confirmed profile, same-window containment, local focus and secure field rejection fixtures.");
#endif
    return 0;
}}
