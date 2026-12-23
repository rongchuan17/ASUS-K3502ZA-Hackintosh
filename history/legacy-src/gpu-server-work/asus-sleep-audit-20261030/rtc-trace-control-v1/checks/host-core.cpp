
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <cassert>
static uint32_t kernelOK,rtcReady,errorCode,started;
static uintptr_t rtcBase,rtcFunction,rtcRecord;static size_t rtcSize;
static const uint8_t kernelUUID[16]={0x12,0x91,0xd4,0x4a,0xc0,0xcd,0x3a,0xc7,0xa9,0xe4,0xca,0x27,0x49,0xb3,0x39,0x59};
static const uint8_t rtcUUID[16]={0x07,0x74,0x14,0x1d,0x5c,0x4d,0x33,0x58,0x96,0x64,0xe5,0x97,0xf8,0x82,0x14,0x7a};
static const uint8_t originalBytes[]={0xe8,0x3b,0xd6,0xff,0xff};
static const uint8_t patchedBytes[]={0x90,0x90,0x90,0x90,0x90};
static uint32_t u32(uintptr_t p){uint32_t n;memcpy(&n,(void*)p,4);return n;}
static void error(uint32_t n){uint32_t zero=0;__atomic_compare_exchange_n(&errorCode,&zero,n,false,__ATOMIC_RELEASE,__ATOMIC_RELAXED);}
static bool inside(uintptr_t p,size_t n,uintptr_t b,size_t z){return p>=b && n<=z && p-b<=z-n;}
static bool uuidMatches(uintptr_t base,size_t limit,const uint8_t id[16]){
    if(!base || limit<32 || u32(base)!=0xfeedfacf)return false;
    uint32_t count=u32(base+16),bytes=u32(base+20);if(count>512 || bytes>32768 || bytes>limit-32)return false;
    uintptr_t pos=base+32,end=pos+bytes;uint32_t found=0;
    for(uint32_t i=0;i<count;i++){
        if(pos>end || end-pos<8)return false;uint32_t kind=u32(pos),n=u32(pos+4);if(n<8 || n>end-pos)return false;
        if(kind==0x1b){if(n!=24 || memcmp((void*)(pos+8),id,16))return false;found++;}pos+=n;
    }return found==1 && pos==end;
}
struct Status{uint32_t version,bytes,kernel_uuid_ok,rtc_uuid_ok,patch_kind,checksum_mask,error,reserved;};
static Status current(){
    Status s={1,sizeof(Status),__atomic_load_n(&kernelOK,__ATOMIC_ACQUIRE),__atomic_load_n(&rtcReady,__ATOMIC_ACQUIRE),0,0,__atomic_load_n(&errorCode,__ATOMIC_ACQUIRE),0};
    if(!s.rtc_uuid_ok)return s;
    static const uint8_t before[]={0x31,0xf6,0x31,0xd2,0xb9,0x1f,0,0,0};
    static const uint8_t originalAlarmBranch[]={0x80,0xbb,0xb3,0,0,0,1,0x0f,0x85,0xca,0,0,0};
    static const uint8_t epilogue[]={0x5b,0x41,0x5e,0x5d,0xc3};
    if(memcmp((void*)(rtcFunction+0x12b),before,sizeof(before)) || memcmp((void*)(rtcFunction+0x210),epilogue,sizeof(epilogue))
       || memcmp((void*)(rtcFunction+0x139),originalAlarmBranch,sizeof(originalAlarmBranch))
       || rtcFunction+0x139+(int64_t)(int32_t)u32((uintptr_t)originalBytes+1)!=rtcRecord){s.error=4;return s;}
    if(!memcmp((void*)(rtcFunction+0x134),patchedBytes,sizeof(patchedBytes)))s.patch_kind=1;
    else if(!memcmp((void*)(rtcFunction+0x134),originalBytes,sizeof(originalBytes)))s.patch_kind=0;
    else{s.patch_kind=2;s.error=5;}
    static const uint32_t offsets[]={0xe40,0xe51,0x113a,0x114b};static const uint8_t protectedWrite[]={0xbe,0xff,0xff,0,0};
    for(unsigned i=0;i<4;i++)if(inside(rtcBase+offsets[i],5,rtcBase,rtcSize) && !memcmp((void*)(rtcBase+offsets[i]),protectedWrite,5))s.checksum_mask|=1u<<i;
    if(s.checksum_mask!=15 && !s.error)s.error=6;
    return s;
}

int main(int argc,char**argv){
 assert(argc==2);FILE*f=fopen(argv[1],"rb");assert(f);auto*b=(uint8_t*)calloc(1,0x5000);assert(fread(b,1,0x5000,f)==0x5000);fclose(f);
 rtcBase=(uintptr_t)b;rtcSize=0x5000;rtcFunction=rtcBase+0x3736;rtcRecord=rtcBase+0xeaa;kernelOK=rtcReady=1;
 assert(uuidMatches(rtcBase,0x5000,rtcUUID));assert(!uuidMatches(rtcBase,31,rtcUUID));assert(!uuidMatches(rtcBase,0x5000,kernelUUID));
 auto s=current();assert(s.patch_kind==0 && s.checksum_mask==0 && s.error==6);
 const unsigned offs[]={0xe40,0xe51,0x113a,0x114b};
 for(auto x:offs){const uint8_t value[]={0xbe,0xff,0xff,0,0};memcpy(b+x,value,5);}
 s=current();assert(s.patch_kind==0 && s.checksum_mask==15 && !s.error);
 memcpy(b+0x386a,patchedBytes,5);s=current();assert(s.version==1 && s.bytes==32 && s.kernel_uuid_ok==1 && s.rtc_uuid_ok==1 && s.patch_kind==1 && s.checksum_mask==15 && !s.error);
 for(auto x:offs){b[x+1]^=1;s=current();assert(s.checksum_mask!=15 && s.error==6);b[x+1]^=1;}
 for(unsigned x=0x386a;x<0x386f;x++){b[x]^=1;s=current();assert(s.patch_kind==2 && s.error==5);b[x]^=1;}
 for(unsigned x=0x3861;x<0x386a;x++){b[x]^=1;s=current();assert(s.error==4);b[x]^=1;}
 for(unsigned x=0x386f;x<0x387c;x++){b[x]^=1;s=current();assert(s.error==4);b[x]^=1;}
 for(unsigned x=0x3946;x<0x394b;x++){b[x]^=1;s=current();assert(s.error==4);b[x]^=1;}
 const uint8_t oldAlarm[]={0x80,0xbb,0xb3,0,0,0,1,0xe9,0xcb,0,0,0,0x90};
 uint8_t originalBranch[13];memcpy(originalBranch,b+0x386f,13);memcpy(b+0x386f,oldAlarm,13);assert(current().error==4);memcpy(b+0x386f,originalBranch,13);
 rtcReady=0;s=current();assert(!s.rtc_uuid_ok && !s.patch_kind);rtcReady=1;kernelOK=0;s=current();assert(!s.kernel_uuid_ok);kernelOK=1;
 error(77);error(88);assert(current().error==77);errorCode=0;
 assert(current().error==0);free(b);puts("PASS: production core accepts exact late1F call NOP with original alarm branch and all four checksum guards; unpatched, prior alarm control, corrupt, and identity gates reject.");
}
