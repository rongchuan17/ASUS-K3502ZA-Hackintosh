#import "prelogin.h"
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/stat.h>
#include <arpa/inet.h>
#include <unistd.h>
#include <errno.h>
#include <string.h>

void ft_wipe(void *p, size_t n) { if (p && n) memset_s(p,n,0,n); }
bool ft_transfer(int fd, void *p, size_t n, bool sendData) {
    uint8_t *b=p;
    while(n) {
        ssize_t r=sendData ? send(fd,b,n,0) : recv(fd,b,n,0);
        if(r<0 && errno==EINTR) continue;
        if(r<=0) return false;
        b+=r; n-=(size_t)r;
    }
    return true;
}
bool ft_send(int fd,uint8_t kind,const void *p,uint32_t n) {
    uint8_t hdr[5]; hdr[0]=kind; uint32_t net=htonl(n); memcpy(hdr+1,&net,4);
    return ft_transfer(fd,hdr,5,true) && (!n || ft_transfer(fd,(void *)p,n,true));
}
bool ft_receive(int fd,uint8_t *kind,void *p,uint32_t *n,uint32_t cap) {
    uint8_t hdr[5]; uint32_t net;
    if(!ft_transfer(fd,hdr,5,false)) return false;
    memcpy(&net,hdr+1,4); *n=ntohl(net); *kind=hdr[0];
    return *n<=cap && (!*n || ft_transfer(fd,p,*n,false));
}
int ft_connect(void) {
    int fd=socket(AF_UNIX,SOCK_STREAM,0); if(fd<0)return -1;
    struct timeval timeout={45,0}; int yes=1;
    setsockopt(fd,SOL_SOCKET,SO_NOSIGPIPE,&yes,sizeof(yes));
    setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof(timeout));
    setsockopt(fd,SOL_SOCKET,SO_SNDTIMEO,&timeout,sizeof(timeout));
    struct sockaddr_un addr={0};addr.sun_family=AF_UNIX;
    strlcpy(addr.sun_path,FT_SOCKET,sizeof(addr.sun_path));
    uid_t uid;gid_t gid;
    if(connect(fd,(struct sockaddr *)&addr,sizeof(addr)) || getpeereid(fd,&uid,&gid) || uid!=0){close(fd);return -1;}
    return fd;
}
uid_t ft_console_uid(void) {
    uid_t uid=(uid_t)-1;gid_t gid;
    CFStringRef name=SCDynamicStoreCopyConsoleUser(NULL,&uid,&gid);
    if(name)CFRelease(name);return uid;
}
bool ft_at_loginwindow(void) {
    uid_t uid;gid_t gid;CFStringRef name=SCDynamicStoreCopyConsoleUser(NULL,&uid,&gid);
    bool yes=name && uid==0 && CFEqual(name,CFSTR("loginwindow"));
    if(name)CFRelease(name);return yes;
}
NSDictionary *ft_config(void) {
    const char *path=FT_BASE "/config.plist";
    struct stat st;
    if(lstat(path,&st)||!S_ISREG(st.st_mode)||st.st_uid!=0||(st.st_mode&0022))return nil;
    return [NSDictionary dictionaryWithContentsOfFile:@(path)];
}
