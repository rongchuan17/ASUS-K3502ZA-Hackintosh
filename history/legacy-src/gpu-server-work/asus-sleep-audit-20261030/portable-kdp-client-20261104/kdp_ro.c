#define _POSIX_C_SOURCE 200809L
#define _DARWIN_C_SOURCE 1
#define _DEFAULT_SOURCE 1
#include "kdp_wire.h"
#include <arpa/inet.h>
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <getopt.h>
#include <inttypes.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

/* Deliberately absent: REATTACH, DISCONNECT, suspend, resume, breakpoints,
 * triggers, reboot, writes, physical memory reads, and automatic discovery. */
typedef struct {
    int request_fd,exception_fd,log_fd;
    uint32_t key;
    uint8_t sequence;
    unsigned timeout_ms,attempts,requests,rejected;
    int64_t session_deadline;
    struct sockaddr_in target;
    const char *failure;
} Session;
static volatile sig_atomic_t interrupted;
static void interrupt_handler(int sig){(void)sig;interrupted=1;}
static int64_t ms_now(void){
    struct timespec t;
    if(clock_gettime(CLOCK_MONOTONIC,&t))return -1;
    return (int64_t)t.tv_sec*1000+t.tv_nsec/1000000;
}
static int write_all(int fd,const void *data,size_t n){
    const uint8_t *p=data;
    while(n){ssize_t k=write(fd,p,n);if(k<0 && errno==EINTR)continue;
        if(k<=0)return -1;p+=(size_t)k;n-=(size_t)k;}
    return 0;
}
static int local_file(int directory,const char *name){
    return openat(directory,name,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);
}
static int random_key(uint32_t *key){
    int fd=open("/dev/urandom",O_RDONLY);
    if(fd<0)return -1;
    for(unsigned tries=0;tries<16;tries++){
        uint8_t raw[4];size_t n=0;
        while(n<sizeof(raw)){
            ssize_t k=read(fd,raw+n,sizeof(raw)-n);
            if(k<0 && errno==EINTR)continue;
            if(k<=0){close(fd);return -1;}n+=(size_t)k;
        }
        *key=kr_u32(raw);if(*key){close(fd);return 0;}
    }
    close(fd);return -1;
}
static int udp_bind(uint16_t *port){
    int fd=socket(AF_INET,SOCK_DGRAM,0);
    if(fd<0)return -1;
    struct sockaddr_in a;memset(&a,0,sizeof(a));a.sin_family=AF_INET;
    a.sin_addr.s_addr=htonl(INADDR_ANY);
    if(bind(fd,(struct sockaddr *)&a,sizeof(a))){close(fd);return -1;}
    socklen_t size=sizeof(a);
    if(getsockname(fd,(struct sockaddr *)&a,&size)){close(fd);return -1;}
    *port=ntohs(a.sin_port);return fd;
}
static void packet_log(Session *s,const char *direction,uint8_t cmd,uint8_t seq,size_t bytes,int result){
    if(s->log_fd>=0){
        char line[256];int n=snprintf(line,sizeof(line),
            "{\"direction\":\"%s\",\"command\":%u,\"sequence\":%u,\"bytes\":%zu,\"check\":%d}\n",
            direction,cmd,seq,bytes,result);
        if(n<0 || (size_t)n>=sizeof(line) || write_all(s->log_fd,line,(size_t)n))s->failure="packet_log_write_failed";
    }
}
static int exchange(Session *s,uint8_t cmd,uint64_t address,uint32_t count,
                    uint16_t reply_port,uint16_t exception_port,uint8_t *answer,size_t *answer_size){
    uint8_t request[20],receive[KDP_RO_MAX_PACKET];
    if(s->requests>=128 || s->sequence>=128){s->failure="session_request_limit";return -1;}
    size_t request_size=kr_request(request,sizeof(request),cmd,s->sequence,s->key,
                                   reply_port,exception_port,address,count);
    if(!request_size){s->failure="request_not_permitted";return -1;}
    s->requests++;
    for(unsigned attempt=0;attempt<s->attempts && !interrupted;attempt++){
        int64_t now=ms_now();
        if(now<0 || now>=s->session_deadline){s->failure="session_timeout";return -1;}
        if(send(s->request_fd,request,request_size,0)!=(ssize_t)request_size){s->failure="udp_send_failed";return -1;}
        packet_log(s,"tx",cmd,s->sequence,request_size,0);
        if(s->failure)return -1;
        int64_t deadline=now+(int64_t)s->timeout_ms;
        if(deadline>s->session_deadline)deadline=s->session_deadline;
        while(!interrupted){
            now=ms_now();if(now<0){s->failure="clock_failed";return -1;}
            if(now>=deadline)break;
            struct pollfd fds[2]={{s->request_fd,POLLIN,0},{s->exception_fd,POLLIN,0}};
            int ready=poll(fds,2,(int)(deadline-now));
            if(ready<0 && errno==EINTR)continue;
            if(ready<0){s->failure="poll_failed";return -1;}
            if(!ready)break;
            if(fds[1].revents&POLLIN){
                struct sockaddr_in peer;socklen_t plen=sizeof(peer);
                ssize_t n=recvfrom(s->exception_fd,receive,sizeof(receive),0,(struct sockaddr *)&peer,&plen);
                if(n>=0 && plen==sizeof(peer) && peer.sin_family==AF_INET &&
                   peer.sin_addr.s_addr==s->target.sin_addr.s_addr && peer.sin_port==s->target.sin_port){
                    packet_log(s,"notification",n>0?receive[0]:0,n>1?receive[1]:0,(size_t)n,0);
                    s->failure="async_notifications_not_supported_initial_halt_only";return -1;
                }
                s->rejected++;
                if(s->rejected>=1024){s->failure="rejected_packet_limit";return -1;}
            }
            if(fds[0].revents&POLLIN){
                struct iovec iov={receive,sizeof(receive)};struct msghdr msg;memset(&msg,0,sizeof(msg));
                msg.msg_iov=&iov;msg.msg_iovlen=1;
                ssize_t n=recvmsg(s->request_fd,&msg,0);
                if(n<0 && errno==EINTR)continue;
                if(n<0){s->failure="udp_receive_failed";return -1;}
                enum kr_check result=(msg.msg_flags&MSG_TRUNC)?KR_LENGTH:
                    kr_reply(receive,(size_t)n,cmd,s->sequence,s->key,count);
                packet_log(s,"rx",n>0?(uint8_t)(receive[0]&0x7f):0,n>1?receive[1]:0,(size_t)n,(int)result);
                if(s->failure)return -1;
                if(result!=KR_OK){
                    s->rejected++;
                    if(s->rejected>=1024){s->failure="rejected_packet_limit";return -1;}
                    continue;
                }
                memcpy(answer,receive,(size_t)n);*answer_size=(size_t)n;s->sequence++;return 0;
            }
            if((fds[0].revents|fds[1].revents)&(POLLERR|POLLNVAL|POLLHUP)){
                s->failure="socket_error";return -1;
            }
        }
    }
    s->failure=interrupted?"local_interrupt_no_detach_sent":"request_timeout";return -1;
}
static int number(const char *s,uint64_t max,uint64_t *out){
    if(!s || !isdigit((unsigned char)*s))return -1;
    char *end;errno=0;unsigned long long n=strtoull(s,&end,0);
    if(errno || *end || n>max)return -1;*out=(uint64_t)n;return 0;
}
static void usage(FILE *out){
    fputs("Offline candidate; only fresh, already-halted x86_64 KDP v12 sessions.\n"
          "kdp-ro --target IPv4 --already-stopped --out NEW_DIRECTORY\n"
          "       [--registers] [--memory-address N --memory-length 1..65536]\n"
          "       [--timeout-ms 1..5000] [--attempts 1..3]\n"
          "Exit closes local sockets only. No disconnect/resume is sent.\n"
          "Target may remain paused; session recovery is not implemented.\n",out);
}
static int selftest(void){
    uint8_t request[20];
    const uint8_t connect_vector[]={0,0,13,0,0x44,0x33,0x22,0x11,0xa0,0xb4,0xa0,0xb9,0};
    const uint8_t memory_vector[]={20,3,20,0,0x44,0x33,0x22,0x11,0x67,0x45,0x23,0x01,0x80,0xff,0xff,0xff,0,4,0,0};
    unsigned failures=0;
    failures+=kr_request(request,sizeof(request),0,0,0x11223344,41140,41145,0,0)!=sizeof(connect_vector);
    failures+=memcmp(request,connect_vector,sizeof(connect_vector))!=0;
    failures+=kr_request(request,sizeof(request),20,3,0x11223344,0,0,UINT64_C(0xffffff8001234567),1024)!=sizeof(memory_vector);
    failures+=memcmp(request,memory_vector,sizeof(memory_vector))!=0;
    for(unsigned cmd=0;cmd<128;cmd++){
        if(!kr_allowed((uint8_t)cmd))failures+=kr_request(request,sizeof(request),(uint8_t)cmd,0,1,41140,41145,0,1)!=0;
    }
    printf("{\"selftest_passed\":%s,\"failures\":%u,\"network_used\":false,\"files_created\":false}\n",failures?"false":"true",failures);
    return failures?1:0;
}
int main(int argc,char **argv){
    const char *target_text=NULL,*outdir=NULL;int confirmed=0,registers=0,have_address=0,have_length=0;
    uint64_t address=0,length=0,timeout=1000,attempts=3,port=41139;
    static const struct option opts[]={
        {"target",required_argument,0,'t'},{"already-stopped",no_argument,0,'s'},
        {"out",required_argument,0,'o'},{"registers",no_argument,0,'r'},
        {"memory-address",required_argument,0,'a'},{"memory-length",required_argument,0,'n'},
        {"timeout-ms",required_argument,0,'w'},{"attempts",required_argument,0,'e'},
        {"test-peer-port",required_argument,0,'p'},{"selftest",no_argument,0,'v'},
        {"help",no_argument,0,'h'}, {0,0,0,0}};
    int c;
    while((c=getopt_long(argc,argv,"",opts,NULL))!=-1){
        switch(c){
        case 't':target_text=optarg;break;case 's':confirmed=1;break;case 'o':outdir=optarg;break;
        case 'r':registers=1;break;
        case 'a':if(number(optarg,UINT64_MAX,&address))goto bad;have_address=1;break;
        case 'n':if(number(optarg,65536,&length)||!length)goto bad;have_length=1;break;
        case 'w':if(number(optarg,5000,&timeout)||!timeout)goto bad;break;
        case 'e':if(number(optarg,3,&attempts)||!attempts)goto bad;break;
        case 'p':if(number(optarg,65535,&port)||!port)goto bad;break;
        case 'v':return selftest();case 'h':usage(stdout);return 0;default:goto bad;
        }
    }
    if(optind!=argc || !target_text || !outdir || !confirmed || have_address!=have_length ||
       (length && address>UINT64_MAX-(length-1)))goto bad;
    struct sockaddr_in target;memset(&target,0,sizeof(target));target.sin_family=AF_INET;
    if(inet_pton(AF_INET,target_text,&target.sin_addr)!=1)goto bad;
    uint32_t target_number=ntohl(target.sin_addr.s_addr);
    if((target_number>>24)==0 || (target_number>>28)>=14)goto bad;
    if(port!=41139 && target.sin_addr.s_addr!=htonl(INADDR_LOOPBACK))goto bad;
    target.sin_port=htons((uint16_t)port);
    if(mkdir(outdir,0700)){perror("new output directory");return 2;}
    int directory=open(outdir,O_RDONLY|O_DIRECTORY|O_NOFOLLOW);
    if(directory<0){perror("output directory");return 2;}
    int summary=local_file(directory,"summary.json"),session_file=local_file(directory,"session.json");
    int packets=local_file(directory,"packets.jsonl");
    int memory_file=have_address?local_file(directory,"memory.bin"):-1;
    int registers_file=registers?local_file(directory,"registers.bin"):-1;
    if(summary<0 || session_file<0 || packets<0 || (have_address && memory_file<0) || (registers && registers_file<0)){
        perror("exclusive diagnostic files");return 2;
    }
    Session s;memset(&s,0,sizeof(s));s.request_fd=s.exception_fd=-1;s.log_fd=packets;
    s.target=target;s.timeout_ms=(unsigned)timeout;s.attempts=(unsigned)attempts;
    uint16_t reply_port=0,exception_port=0;uint32_t version=0,feature=0,cpu_mask=0,cpu_type=0,cpu_subtype=0;
    uint32_t remote_error=0;size_t memory_saved=0,registers_saved=0;int connected=0,success=0;
    const char *stage="local_setup";uint8_t response[KDP_RO_MAX_PACKET];size_t response_size=0;
    signal(SIGINT,interrupt_handler);signal(SIGTERM,interrupt_handler);
    if(random_key(&s.key)){s.failure="random_key_failed";goto done;}
    s.request_fd=udp_bind(&reply_port);s.exception_fd=udp_bind(&exception_port);
    if(s.request_fd<0 || s.exception_fd<0){s.failure="socket_bind_failed";goto done;}
    if(connect(s.request_fd,(struct sockaddr *)&target,sizeof(target))){s.failure="udp_connect_failed";goto done;}
    s.session_deadline=ms_now()+60000;
    stage="CONNECT";
    if(exchange(&s,KDP_RO_CONNECT,0,0,reply_port,exception_port,response,&response_size))goto done;
    remote_error=kr_u32(response+8);if(remote_error){s.failure="connect_rejected_no_reattach_attempted";goto done;}connected=1;
    stage="VERSION";
    if(exchange(&s,KDP_RO_VERSION,0,0,reply_port,exception_port,response,&response_size))goto done;
    version=kr_u32(response+8);feature=kr_u32(response+12);
    if(version!=12){s.failure="only_protocol_version_12_qualified_by_this_codec";goto done;}
    stage="HOSTINFO";
    if(exchange(&s,KDP_RO_HOSTINFO,0,0,reply_port,exception_port,response,&response_size))goto done;
    cpu_mask=kr_u32(response+8);cpu_type=kr_u32(response+12);cpu_subtype=kr_u32(response+16);
    if(cpu_type!=UINT32_C(0x01000007)){s.failure="only_x86_64_target_supported";goto done;}
    if(registers){
        stage="READREGS";
        if(exchange(&s,KDP_RO_READREGS,0,0,reply_port,exception_port,response,&response_size))goto done;
        remote_error=kr_u32(response+8);if(remote_error){s.failure="register_read_rejected";goto done;}
        registers_saved=response_size-12;
        if(write_all(registers_file,response+12,registers_saved)){s.failure="register_output_failed";goto done;}
    }
    while(memory_saved<(size_t)length){
        stage="READMEM64";uint32_t count=(uint32_t)((size_t)length-memory_saved);
        if(count>KDP_RO_MAX_DATA)count=KDP_RO_MAX_DATA;
        if(exchange(&s,KDP_RO_READMEM64,address+memory_saved,count,reply_port,exception_port,response,&response_size))goto done;
        remote_error=kr_u32(response+8);size_t got=response_size-12;
        if(got && write_all(memory_file,response+12,got)){s.failure="memory_output_failed";goto done;}
        memory_saved+=got;
        if(remote_error){s.failure="memory_read_incomplete_remote_error";goto done;}
    }
    stage="complete";success=1;
done:
    if(s.request_fd>=0)close(s.request_fd);if(s.exception_fd>=0)close(s.exception_fd);
    struct stat actual;
    if(memory_file>=0 && !fstat(memory_file,&actual))memory_saved=(size_t)actual.st_size;
    if(registers_file>=0 && !fstat(registers_file,&actual))registers_saved=(size_t)actual.st_size;
    int payload_files[]={packets,memory_file,registers_file};
    for(size_t i=0;i<sizeof(payload_files)/sizeof(payload_files[0]);i++){
        if(payload_files[i]>=0 && fsync(payload_files[i])){
            success=0;s.failure="payload_fsync_failed";
        }
    }
    char body[2048];int n=snprintf(body,sizeof(body),
        "{\"schema\":1,\"target\":\"%s\",\"target_port\":%u,\"connect_reply_accepted\":%s,"
        "\"target_session_may_exist\":%s,"
        "\"success\":%s,\"stage\":\"%s\",\"failure\":\"%s\",\"remote_error\":%u,"
        "\"version\":%u,\"feature\":%u,\"cpu_mask\":%u,\"cpu_type\":%u,\"cpu_subtype\":%u,"
        "\"register_flavor\":4,\"register_state_scope\":\"stopped_saved_state_not_per_cpu\","
        "\"registers_saved\":%zu,\"memory_address\":\"0x%016" PRIx64 "\",\"memory_requested\":%" PRIu64 ","
        "\"memory_saved\":%zu,\"requests\":%u,\"rejected_packets\":%u,"
        "\"disconnect_sent\":false,\"resume_sent\":false,\"target_execution_state_after_exit\":\"not_controlled\"}\n",
        target_text,(unsigned)port,connected?"true":"false",s.requests?"true":"false",success?"true":"false",stage,
        s.failure?s.failure:"",remote_error,version,feature,cpu_mask,cpu_type,cpu_subtype,
        registers_saved,address,length,memory_saved,s.requests,s.rejected);
    if(n<0 || (size_t)n>=sizeof(body) || write_all(summary,body,(size_t)n)){success=0;fputs("summary write failed\n",stderr);}
    n=snprintf(body,sizeof(body),"{\"key\":%u,\"reply_port\":%u,\"exception_port\":%u,\"next_sequence\":%u,\"recovery_implemented\":false}\n",s.key,reply_port,exception_port,s.sequence);
    if(n<0 || (size_t)n>=sizeof(body) || write_all(session_file,body,(size_t)n)){success=0;fputs("session metadata write failed\n",stderr);}
    int files[]={summary,session_file,packets,memory_file,registers_file};
    for(size_t i=0;i<sizeof(files)/sizeof(files[0]);i++)if(files[i]>=0){if(fsync(files[i]))success=0;close(files[i]);}
    close(directory);
    fprintf(stderr,"KDP read-only candidate: %s at %s; local sockets closed. No detach/resume sent.\n",success?"completed":"failed",stage);
    if(s.requests)fputs("A sent CONNECT may establish a session even if its reply is lost. The target may still be paused and connected. Session recovery is not implemented.\n",stderr);
    return success?0:3;
bad:
    usage(stderr);return 2;
}
