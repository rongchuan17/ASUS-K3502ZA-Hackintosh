/* Actual wrapper code with native routines mocked. Never uses kernel/hardware APIs. */
#define ASUS_STAGE_HOST_TEST
#include "Observer.cpp"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <csetjmp>
alignas(4096) static uint8_t arena[4096];
static unsigned calls[8],scenario;
static std::jmp_buf resume;
static void flushMock(void*,void*,size_t){}
static void rtcMock(void *that,uint32_t a,uint32_t b,uint32_t phase) {assert(that==(void*)0x123 && a==9 && b==10 && phase==31);calls[3]++;}
static uint32_t hwMock(uint32_t value,void *reg) {
    assert(value==0x2400 && reg==(void*)0x456);calls[6]++;
    if(scenario==1)std::longjmp(resume,1);return 0x11223344;
}
static uint32_t writeMock(uint64_t value,void *reg){assert(value==0x24 && reg==(void*)0x789);calls[7]++;return 0x55667788;}
static uint32_t legacyMock(uint8_t state) {
    assert(state==3);calls[4]++;hostCaller=pm1aCaller;auto result=wrapHWWrite(0x2400,(void*)0x456);assert(result==0x11223344);return 0xaabbccdd;
}
static uint32_t extendedMock(uint8_t state) {
    assert(state==3);calls[5]++;hostCaller=extCaller;auto result=wrapWrite(0x24,(void*)0x789);assert(result==0x55667788);return 0xdeadbeef;
}
static void callbackMock(void *that,void *arg) {
    assert(that==(void*)0x123);calls[2]++;wrapRTC(that,9,10,31);
    if((uintptr_t)arg==3){if(scenario==2)assert(wrapExtended(3)==0xdeadbeef);else assert(wrapLegacy(3)==0xaabbccdd);}
}
static void lowMock(CPUCallback cb,void *arg) {
    assert(cb==(CPUCallback)0x900 && arg==(void*)0xabc);calls[0]++;
    if(!setjmp(resume))wrapCallback((void*)0x123,(void*)3);
}
static void idleMock(CPUCallback cb,void *arg){assert(cb==(CPUCallback)0x900 && arg==(void*)0xabc);calls[1]++;wrapCallback((void*)0x123,(void*)0);}
static void init(unsigned which,bool arm=true) {
    memset(calls,0,sizeof(calls));scenario=which;hostCPU=2;hostFlags=0;hostCaller=0;
    uint8_t boot[16]={1},gen[16]={2};assert(jr_init(&journal,arena,caseBytes,boot,gen,flushMock,nullptr));
    mode=arm?ARMED:IDLE;pageReady=mappingReady=1;used=1;cbSeen=branchKind=0;state=JR_UNKNOWN;
    if(arm)assert(jr_append(&journal,JR_ARMED,JR_UNKNOWN,0));
    original[0]=(uintptr_t)lowMock;original[1]=(uintptr_t)idleMock;original[2]=(uintptr_t)callbackMock;original[3]=(uintptr_t)rtcMock;
    original[4]=(uintptr_t)legacyMock;original[5]=(uintptr_t)extendedMock;original[6]=(uintptr_t)hwMock;original[7]=(uintptr_t)writeMock;
    pm1aCaller=11;pm1bCaller=12;extCaller=13;
}
static unsigned count(uint32_t event) {
    unsigned n=0;for(unsigned i=0;i<journal.next-1;i++)if(((JRRecord*)(arena+80+i*80))->event==event)n++;return n;
}
int main() {
    unsigned checks=0;
    init(0);wrapSleep((CPUCallback)0x900,(void*)0xabc);
    assert(mode==DONE && calls[0]==1 && calls[2]==1 && calls[3]==1 && calls[4]==1 && calls[6]==1);
    assert(count(JR_PM1A_RETURN)==1 && count(JR_LEGACY_RETURN)==1 && count(JR_CALLBACK_RETURN)==1 && count(JR_SLEEP_RETURN)==1);checks++;
    init(1);wrapSleep((CPUCallback)0x900,(void*)0xabc);
    assert(mode==DONE && calls[0]==1 && calls[2]==1 && calls[3]==1 && calls[4]==1 && calls[6]==1);
    assert(count(JR_PM1A_ENTRY)==1 && !count(JR_PM1A_RETURN) && !count(JR_LEGACY_RETURN) && !count(JR_CALLBACK_RETURN) && count(JR_SLEEP_RETURN)==1);checks++;
    init(2);wrapSleep((CPUCallback)0x900,(void*)0xabc);
    assert(mode==DONE && calls[5]==1 && calls[7]==1 && count(JR_EXTWRITE_RETURN)==1 && count(JR_EXTENDED_RETURN)==1);checks++;
    init(0);wrapIdle((CPUCallback)0x900,(void*)0xabc);
    assert(mode==DONE && calls[1]==1 && calls[2]==1 && calls[3]==1 && !calls[4] && count(JR_CALLBACK_ENTRY)==1 && count(JR_IDLE_RETURN)==1);checks++;
    init(0,false);wrapSleep((CPUCallback)0x900,(void*)0xabc);
    assert(mode==IDLE && calls[0]==1 && calls[2]==1 && calls[3]==1 && calls[4]==1 && calls[6]==1 && journal.next==2);checks++;
    init(0);hostFlags=0x200;wrapSleep((CPUCallback)0x900,(void*)0xabc);
    assert(mode==FAULT && count(JR_FAULT)==1 && !count(JR_SLEEP_ENTRY) && calls[0]==1 && calls[2]==1 && calls[6]==1);checks++;
    init(0);mode=ACTIVE;ownerCPU=hostCPU;cbSeen=1;branchKind=1;hostCaller=99;
    auto n=journal.next;assert(wrapHWWrite(0x2400,(void*)0x456)==0x11223344 && calls[6]==1 && journal.next==n);checks++;
    hostCPU=3;hostCaller=pm1aCaller;assert(wrapHWWrite(0x2400,(void*)0x456)==0x11223344 && calls[6]==2 && journal.next==n);checks++;
    init(0);wrapSleep((CPUCallback)0x900,(void*)0xabc);auto after=journal.next;wrapSleep((CPUCallback)0x900,(void*)0xabc);
    assert(calls[0]==2 && journal.next==after && used==1);checks++;
    std::printf("{\"wrapper_checks\":%u,\"passed\":true,\"native_power_calls\":0,\"hardware_tested\":false}\n",checks);
}
