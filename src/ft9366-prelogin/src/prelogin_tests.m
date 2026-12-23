#import "prelogin.h"
#include "ft9366_macos.h"
#include <sys/socket.h>
#include <sys/stat.h>
#include <arpa/inet.h>
#include <unistd.h>
#include <fcntl.h>
#include <assert.h>
#include "login_state.h"

int main(void){@autoreleasepool{
    /* Real 1.0.1 failure: NULL user / UID -1 despite a graphical root session.
     * Accept only with independent root console ownership and root loginwindow. */
    assert(ft_prelogin_policy(false,(uid_t)-1,false,true,0,218));
    assert(ft_prelogin_policy(false,0,false,true,0,218));
    assert(ft_prelogin_policy(true,0,true,true,0,218));
    assert(!ft_prelogin_policy(false,(uid_t)-1,false,true,501,218));
    assert(!ft_prelogin_policy(false,(uid_t)-1,false,false,0,218));
    assert(!ft_prelogin_policy(false,(uid_t)-1,false,true,0,0));
    assert(!ft_prelogin_policy(true,501,false,true,0,218));
    assert(!ft_prelogin_policy(false,501,false,true,0,218));
    assert(!ft_prelogin_policy(true,0,false,true,0,218));
    assert(!ft_prelogin_policy(true,248,false,true,0,218));
    assert(!ft_prelogin_policy(true,501,false,true,501,0));
    puts("PASS: observed NULL-console-user regression; explicit loginwindow; active user, API error, missing console/process, root login and setup-user rejection.");
    int pair[2];assert(socketpair(AF_UNIX,SOCK_STREAM,0,pair)==0);
    uint8_t out[16]={0},kind;uint32_t len;
    assert(ft_send(pair[0],FT_STATUS,NULL,0));
    assert(ft_receive(pair[1],&kind,out,&len,sizeof(out)) && kind==FT_STATUS && len==0);
    assert(ft_send(pair[0],FT_ERROR,"example",7));
    assert(ft_receive(pair[1],&kind,out,&len,sizeof(out)) && len==7 && !memcmp(out,"example",7));
    uint8_t bad[5]={FT_STORE};uint32_t net=htonl(FT_MAX_SECRET+1);memcpy(bad+1,&net,4);
    assert(write(pair[0],bad,5)==5);
    assert(!ft_receive(pair[1],&kind,out,&len,sizeof(out)));
    close(pair[0]);close(pair[1]);
    assert(socketpair(AF_UNIX,SOCK_STREAM,0,pair)==0);
    assert(write(pair[0],bad,2)==2);close(pair[0]);
    assert(!ft_receive(pair[1],&kind,out,&len,sizeof(out)));close(pair[1]);
    uint8_t sensitive[8];memset(sensitive,0x55,8);ft_wipe(sensitive,8);
    for(int i=0;i<8;i++)assert(sensitive[i]==0);

    NSString *dir=[NSTemporaryDirectory() stringByAppendingPathComponent:NSUUID.UUID.UUIDString];
    NSFileManager *fm=NSFileManager.defaultManager;
    assert([fm createDirectoryAtPath:dir withIntermediateDirectories:NO attributes:@{NSFilePosixPermissions:@0700} error:NULL]);
    NSString *path=[dir stringByAppendingPathComponent:@"sample.fttpl"];
    uint8_t *data=calloc(1,12+FT_TEMPLATE_PACKED_SIZE);assert(data);
    memcpy(data,"FT9366T1",8);data[8]=1;
    FtTemplate *t=calloc(1,sizeof(*t));assert(t);t->n=1;ft_template_pack(t,data+12);free(t);
    int fd=open(path.fileSystemRepresentation,O_WRONLY|O_CREAT|O_EXCL,0600);assert(fd>=0);
    assert(write(fd,data,12+FT_TEMPLATE_PACKED_SIZE)==12+FT_TEMPLATE_PACKED_SIZE);close(fd);free(data);
    FtTemplateSet sets[16]={0};char names[16][64];
    assert(ft_store_load_all_in_directory(dir.fileSystemRepresentation,getuid(),names,sets,16)==1);ft_tset_free(&sets[0]);
    chmod(path.fileSystemRepresentation,0666);
    assert(ft_store_load_all_in_directory(dir.fileSystemRepresentation,getuid(),names,sets,16)==0);
    chmod(path.fileSystemRepresentation,0600);chmod(dir.fileSystemRepresentation,0777);
    assert(ft_store_load_all_in_directory(dir.fileSystemRepresentation,getuid(),names,sets,16)==0);
    chmod(dir.fileSystemRepresentation,0700);
    NSString *link=[dir stringByAppendingString:@".link"];
    assert(symlink(dir.fileSystemRepresentation,link.fileSystemRepresentation)==0);
    assert(ft_store_load_all_in_directory(link.fileSystemRepresentation,getuid(),names,sets,16)==0);
    unlink(link.fileSystemRepresentation);
    NSString *saved=[dir stringByAppendingPathComponent:@"saved.bin"];
    assert(rename(path.fileSystemRepresentation,saved.fileSystemRepresentation)==0);
    assert(symlink(saved.fileSystemRepresentation,path.fileSystemRepresentation)==0);
    assert(ft_store_load_all_in_directory(dir.fileSystemRepresentation,getuid(),names,sets,16)==0);
    unlink(path.fileSystemRepresentation);
    assert(rename(saved.fileSystemRepresentation,path.fileSystemRepresentation)==0);
    assert(truncate(path.fileSystemRepresentation,13)==0);
    assert(ft_store_load_all_in_directory(dir.fileSystemRepresentation,getuid(),names,sets,16)==0);
    assert([fm removeItemAtPath:dir error:NULL]);
    puts("PASS: framed protocol, oversized/truncated input, secret buffer wipe, protected template load, writable file/directory rejection, symlink file/directory rejection, truncated enrollment rejection.");
    return 0;
}}
