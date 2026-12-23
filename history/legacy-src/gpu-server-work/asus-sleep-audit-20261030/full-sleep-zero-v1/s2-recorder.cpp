#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOKitLib.h>
#include <sys/sysctl.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <time.h>
#include <signal.h>
#include <zlib.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>

struct Header {uint32_t magic,version,capacity,next,stride,reserved[3];};
struct Event {uint32_t begin,event;uint64_t ns;uint32_t fb,power,life,detail,end,reserved;};
struct Trace {Header h;Event e[128];};
static_assert(sizeof(Header)==32 && sizeof(Event)==40 && sizeof(Trace)==5152,"S2 ABI");
static volatile sig_atomic_t stopRequested=0;
static void stop(int){stopRequested=1;}
static bool valid(const Trace &t){
    if(t.h.magic!=0x32505341 || t.h.version!=2 || t.h.capacity!=128 || t.h.stride!=40 ||
       t.h.next>=0xfffffe00 || t.h.reserved[0] || t.h.reserved[1] || t.h.reserved[2])return false;
    const uint32_t first=t.h.next>127?t.h.next-127:1;
    for(uint32_t s=first;s<=t.h.next;++s){
        const auto &e=t.e[(s-1)%128];
        if(e.begin!=s || e.end!=s || e.reserved)return false;
    }
    if(t.h.next<128)for(uint32_t s=t.h.next;s<128;++s)
        if(t.e[s].begin || t.e[s].end)return false;
    return true;
}
static bool readTrace(io_registry_entry_t root,Trace &t){
    auto value=IORegistryEntryCreateCFProperty(root,CFSTR("asus-sleepdiag-trace-s2"),kCFAllocatorDefault,0);
    if(!value)return false;
    const bool good=CFGetTypeID(value)==CFDataGetTypeID() && CFDataGetLength((CFDataRef)value)==sizeof(t);
    if(good)memcpy(&t,CFDataGetBytePtr((CFDataRef)value),sizeof(t));
    CFRelease(value);return good && valid(t);
}
static uint64_t ns(clockid_t kind){timespec t{};if(clock_gettime(kind,&t))return 0;return uint64_t(t.tv_sec)*1000000000ULL+t.tv_nsec;}
static bool writeAll(int fd,const char *p,size_t n){
    while(n){ssize_t done=write(fd,p,n);if(done<0 && errno==EINTR)continue;if(done<=0)return false;p+=done;n-=size_t(done);}return true;
}
static bool record(int fd,const char *boot,const Trace &t,bool &fullSync){
    constexpr char digits[]="0123456789abcdef";
    char hex[sizeof(t)*2+1];const auto *b=reinterpret_cast<const unsigned char *>(&t);
    for(size_t i=0;i<sizeof(t);++i){hex[i*2]=digits[b[i]>>4];hex[i*2+1]=digits[b[i]&15];}hex[sizeof(t)*2]=0;
    const uint32_t crc=uint32_t(crc32(0,b,sizeof(t)));
    char line[11000];int n=snprintf(line,sizeof(line),"{\"version\":1,\"boot_uuid\":\"%s\",\"observed_wall_ns\":%llu,\"sequence\":%u,\"bytes\":%zu,\"crc32\":\"%08x\",\"trace_hex\":\"%s\"}\n",boot,(unsigned long long)ns(CLOCK_REALTIME),t.h.next,sizeof(t),crc,hex);
    if(n<0 || size_t(n)>=sizeof(line) || !writeAll(fd,line,size_t(n)) || fsync(fd))return false;
    if(fcntl(fd,F_FULLFSYNC)==0)fullSync=true;
    else if(errno!=ENOTSUP && errno!=EINVAL)return false;
    return true;
}
static int selfTest(){
    Trace t{};t.h={0x32505341,2,128,0,40,{0,0,0}};
    if(!valid(t))return 1;
    t.h.next=1;if(valid(t))return 2;
    t.e[0]={1,50,10,0,2,2,1,1,0};if(!valid(t))return 3;
    t.e[0].end=0;if(valid(t))return 4;t.e[0].end=1;
    t.h.reserved[0]=1;if(valid(t))return 5;t.h.reserved[0]=0;
    t.h.next=129;for(uint32_t s=2;s<=129;++s)t.e[(s-1)%128]={s,50,10,0,2,2,1,s,0};
    if(!valid(t))return 6;
    if(crc32(0,reinterpret_cast<const Bytef *>("123456789"),9)!=0xcbf43926)return 7;
    puts("{\"self_tests\":7,\"passed\":true,\"IOKit_calls\":0}");return 0;
}
int main(int argc,char **argv){
    if(argc==2 && !strcmp(argv[1],"--self-test"))return selfTest();
    if(argc!=4 || strcmp(argv[1],"--capture")){fprintf(stderr,"Usage: --self-test OR --capture NEW_OUTPUT_FILE SECONDS(1..180)\n");return 2;}
    char *end=nullptr;long seconds=strtol(argv[3],&end,10);if(!end || *end || seconds<1 || seconds>180)return 2;
    char boot[128]{};size_t bootSize=sizeof(boot);
    if(sysctlbyname("kern.bootsessionuuid",boot,&bootSize,nullptr,0) || strlen(boot)!=36)return 3;
    for(const char *c=boot;*c;++c)if(!((*c>='0' && *c<='9') || (*c>='A' && *c<='F') || (*c>='a' && *c<='f') || *c=='-'))return 3;
    auto root=IORegistryGetRootEntry(kIOMainPortDefault);if(!root)return 4;
    int fd=open(argv[2],O_WRONLY|O_CREAT|O_EXCL,0600);if(fd<0){IOObjectRelease(root);perror("new output");return 5;}
    signal(SIGINT,stop);signal(SIGTERM,stop);
    const uint64_t until=ns(CLOCK_MONOTONIC)+uint64_t(seconds)*1000000000ULL;
    uint32_t lastSequence=0,lastCRC=0;bool have=false,fullSync=false;
    unsigned samples=0,unstable=0,records=0;int error=0;
    do{
        Trace a{},b{};++samples;
        if(readTrace(root,a) && readTrace(root,b) && !memcmp(&a,&b,sizeof(a))){
            const auto crc=uint32_t(crc32(0,reinterpret_cast<const Bytef *>(&a),sizeof(a)));
            if(!have || a.h.next!=lastSequence || crc!=lastCRC){
                if(!record(fd,boot,a,fullSync)){error=6;break;}
                lastSequence=a.h.next;lastCRC=crc;have=true;++records;
                printf("{\"recorded_sequence\":%u,\"boot_uuid\":\"%s\"}\n",lastSequence,boot);fflush(stdout);
            }
        }else ++unstable;
        timespec pause{0,20000000};nanosleep(&pause,nullptr);
    }while(!stopRequested && ns(CLOCK_MONOTONIC)<until);
    close(fd);IOObjectRelease(root);
    printf("{\"samples\":%u,\"records\":%u,\"unstable_samples\":%u,\"fullsync_succeeded\":%s,\"power_actions\":0,\"error\":%d}\n",samples,records,unstable,fullSync?"true":"false",error);
    return error?error:(have?0:7);
}
