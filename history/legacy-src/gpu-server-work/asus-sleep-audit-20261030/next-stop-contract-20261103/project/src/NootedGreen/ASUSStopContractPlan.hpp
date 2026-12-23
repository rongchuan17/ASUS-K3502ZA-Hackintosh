#pragma once
#include <stddef.h>
#include <stdint.h>

// Classification only: no native text writes, PM hooks, waits, or MMIO.
// Accept only the exact native power-0 and IOService stop call sites.
namespace ASUSStopContract {
constexpr size_t TextBytes=0xc8000, StopEntry=0x267ac, Selector=0x2a9b6;
constexpr size_t CallWindow=0x2aa62, PoweroffReturn=0x2aa6f;
constexpr size_t ServiceStopEntry=0x263c8, ServiceCallWindow=0x2645b, ServiceStopReturn=0x26463;
constexpr uint8_t ServiceEntryBytes[]={0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x53,0x50,0x49,0x89,0xf6,0x49,0x89,0xff};
// this -> RDI; CALL stop; restore trace manager argument for shutdown.
constexpr uint8_t ServiceCallBytes[]={0x4c,0x89,0xff,0xe8,0x49,0x03,0,0,0x48,0x89,0xdf};
constexpr uint8_t UUID[]={0xba,0x3a,0xa1,0xc0,0xfe,0x6b,0x33,0xb3,0x9d,0x85,0x73,0xf8,0x48,0x39,0x4e,0x3d};
constexpr uint8_t EntryBytes[]={0x55,0x48,0x89,0xe5,0x53,0x50,0x48,0x89,0xfb,0x80,0x8f,0xb0,0x0e,0,0,0x40};
// Includes RSI -> R14, state-2 branch, and nonzero-state branch over the stop.
constexpr uint8_t SelectorBytes[]={
    0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x53,0x50,0x49,0x89,0xf6,0x48,0x89,0xfb,
    0x48,0x83,0xfe,0x02,0x0f,0x84,0xab,0,0,0,0x4d,0x85,0xf6,0x0f,0x85,0x61,0x01,0,0};
// interruptBridgeWillSleep; this -> RDI; CALL stop; clear engine flag; JMP tail.
constexpr uint8_t CallBytes[]={
    0xe8,0xad,0,0x02,0,0x48,0x89,0xdf,0xe8,0x3d,0xbd,0xff,0xff,
    0xc6,0x83,0x54,0x1c,0,0,0,0xe9,0x9a,0,0,0};
inline uint32_t u32(const uint8_t *p){return uint32_t(p[0])|uint32_t(p[1])<<8|uint32_t(p[2])<<16|uint32_t(p[3])<<24;}
inline uint64_t u64(const uint8_t *p){return uint64_t(u32(p))|uint64_t(u32(p+4))<<32;}
inline bool equal(const uint8_t *a,const uint8_t *b,size_t n){for(size_t i=0;i<n;++i)if(a[i]!=b[i])return false;return true;}
inline bool identity(const uint8_t *image,size_t size){
    if(!image || size<TextBytes || u32(image)!=0xfeedfacf || u32(image+4)!=0x01000007 || u32(image+12)!=0xb)return false;
    const uint32_t count=u32(image+16),bytes=u32(image+20);
    if(bytes>size-32 || count>bytes/8)return false;
    const size_t limit=32+bytes;size_t off=32;bool uuid=false,text=false;
    constexpr uint8_t textName[]={'_','_','T','E','X','T',0,0,0,0,0,0,0,0,0,0};
    constexpr uint8_t codeName[]={'_','_','t','e','x','t',0,0,0,0,0,0,0,0,0,0};
    for(uint32_t i=0;i<count;++i){
        if(off>limit || limit-off<8)return false;
        const uint32_t cmd=u32(image+off),n=u32(image+off+4);
        if(n<8 || n>limit-off)return false;
        if(cmd==0x1b){if(uuid || n!=24 || !equal(image+off+8,UUID,sizeof(UUID)))return false;uuid=true;}
        if(cmd==0x19){
            if(n<72 || u32(image+off+64)>(n-72)/80)return false;
            if(equal(image+off+8,textName,sizeof(textName))){
                // KC headers retain collection-relative file offsets and a
                // nonzero preferred VM base. Classify by image-relative code,
                // not by assuming standalone Mach-O segment addresses are zero.
                const uint64_t vm=u64(image+off+24),file=u64(image+off+40);
                if(text || vm>UINT64_MAX-TextBytes || file>UINT32_MAX-TextBytes ||
                   u64(image+off+32)!=TextBytes || u64(image+off+48)!=TextBytes ||
                   u32(image+off+56)!=5 || u32(image+off+60)!=5)return false;
                bool code=false;
                for(uint32_t j=0;j<u32(image+off+64);++j){
                    const auto *s=image+off+72+j*80;
                    if(equal(s,codeName,sizeof(codeName))){
                        if(code || !equal(s+16,textName,sizeof(textName)) || u64(s+32)!=vm+0x38f0 ||
                           u64(s+40)!=0x8d3d5 || u32(s+48)!=file+0x38f0)return false;
                        code=true;
                    }
                }
                if(!code)return false;
                text=true;
            }
        }
        off+=n;
    }
    return uuid && text && off==limit;
}
// Called before the existing stop entry route overwrites EntryBytes.
inline bool preflight(const uint8_t *image,size_t size){
    return identity(image,size) && equal(image+StopEntry,EntryBytes,sizeof(EntryBytes)) &&
        equal(image+Selector,SelectorBytes,sizeof(SelectorBytes)) && equal(image+CallWindow,CallBytes,sizeof(CallBytes)) &&
        equal(image+ServiceStopEntry,ServiceEntryBytes,sizeof(ServiceEntryBytes)) &&
        equal(image+ServiceCallWindow,ServiceCallBytes,sizeof(ServiceCallBytes));
}
enum Reason : uint32_t { Legacy=0, Poweroff=1, ServiceStop=2 };
inline uintptr_t admittedBase(const uint8_t *image,size_t size,uintptr_t base){
    if(!base || base>UINTPTR_MAX-PoweroffReturn || !preflight(image,size))return 0;
    return base;
}
inline Reason classify(uintptr_t admitted,uintptr_t caller){
    if(!admitted || admitted>UINTPTR_MAX-PoweroffReturn)return Legacy;
    if(caller==admitted+PoweroffReturn)return Poweroff;
    if(caller==admitted+ServiceStopReturn)return ServiceStop;
    return Legacy;
}
}
