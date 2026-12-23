#include <Headers/kern_api.hpp>
#include <Headers/plugin_start.hpp>
#include "ObserveCore.hpp"

static RTCObserve::Buffer buffer;
static mach_vm_address_t originalRead=0,originalStart=0;
static const char *rtcPath="/System/Library/Extensions/AppleRTC.kext/Contents/MacOS/AppleRTC";
static KernelPatcher::KextInfo rtcInfo {"com.apple.driver.AppleRTC",&rtcPath,1,{true},{},KernelPatcher::KextInfo::Unloaded};

// Observe native rtcSafeRead results after its existing UIP validation.
// Original called exactly once. No additional device read, log, allocation,
// wait, registry operation, or object-field dereference in either wrapper.
static uint8_t readRTC(void *that,uint32_t offset) {
    uint8_t result=FunctionCast(readRTC,originalRead)(that,offset);
    buffer.observe(reinterpret_cast<uint64_t>(that),offset,result);
    return result;
}
static bool startRTC(void *that,IOService *provider) {
    bool capture=buffer.begin(reinterpret_cast<uint64_t>(that));
    bool result=FunctionCast(startRTC,originalStart)(that,provider);
    if (capture) buffer.end(result);
    return result;
}
static void install(void *,KernelPatcher &patcher,size_t index,mach_vm_address_t address,size_t size) {
    if (index!=rtcInfo.loadIndex) return;
    static bool attempted=false;
    if (attempted) return;attempted=true;
    auto *root=IORegistryEntry::getRegistryRoot();
    auto *data=root?OSData::withBytesNoCopy(&buffer,sizeof(buffer)):nullptr;
    if (!data) return;
    bool published=root->setProperty("asus-rtc-start-observer-v1",data);data->release();
    if (!published) return;
    root->setProperty("asus-rtc-start-observer-build","rtc-start-read-v1");
    auto valid=[&](mach_vm_address_t a,size_t n) {return a>=address && n<=size && a-address<=size-n;};
    auto read=patcher.solveSymbol(index,"__ZN8AppleRTC11rtcSafeReadEj",address,size);patcher.clearError();
    auto start=patcher.solveSymbol(index,"__ZN8AppleRTC5startEP9IOService",address,size);patcher.clearError();
    static const uint8_t readPrefix[]={0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x55,0x41,0x54,0x53,0x50,0x89,0xf3,0x3b,0xb7,0xac,0x0,0x0,0x0,0x73,0x4a};
    static const uint8_t startPrefix[]={0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x55,0x41,0x54,0x53,0x48,0x83,0xec,0x68,0x49,0x89,0xf6,0x48,0x89,0xfb,0x48};
    if (!valid(read,sizeof(readPrefix)) || !valid(start,sizeof(startPrefix)) ||
        memcmp(reinterpret_cast<void *>(read),readPrefix,sizeof(readPrefix)) ||
        memcmp(reinterpret_cast<void *>(start),startPrefix,sizeof(startPrefix))) {
        buffer.hookState=0x80000001;return;
    }
    buffer.hookState=1;
    KernelPatcher::RouteRequest routes[]={
        {"__ZN8AppleRTC11rtcSafeReadEj",readRTC,originalRead},
        {"__ZN8AppleRTC5startEP9IOService",startRTC,originalStart},
    };
    bool routed=patcher.routeMultiple(index,routes,address,size);patcher.clearError();
    static const uint8_t readLengths[]={6,8,10,12,13,14,16};
    static const uint8_t startLengths[]={6,8,10,12,13,17};
    buffer.copiedRead=RTCObserve::verify(originalRead,read,readPrefix,readLengths,sizeof(readLengths));
    buffer.copiedStart=RTCObserve::verify(originalStart,start,startPrefix,startLengths,sizeof(startLengths));
    __atomic_store_n(&buffer.hookState,routed && buffer.copiedRead && buffer.copiedStart?3:0x80000002,__ATOMIC_RELEASE);
}
static void init() {
    if (!checkKernelArgument("-asusrtctrace")) return;
    lilu.onKextLoadForce(&rtcInfo,1,install,nullptr);
}
PluginConfiguration ADDPR(config) {
    xStringify(PRODUCT_NAME),parseModuleVersion(xStringify(MODULE_VERSION)),
    LiluAPI::AllowNormal,nullptr,0,nullptr,0,nullptr,0,
    KernelVersion::Tahoe,KernelVersion::Tahoe,init
};
