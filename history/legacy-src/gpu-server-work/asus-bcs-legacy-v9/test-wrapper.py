from pathlib import Path
import subprocess
r=Path(__file__).resolve().parent;s=(r/'source/src/NootedGreen/kern_gen11.cpp').read_text();core=s[s.index('static mach_vm_address_t gAsusFastCopyOriginal=0'):s.index('static uint64_t xeRbWriteStamp(')]
head='''#include <cstdint>
#include <cstring>
#include <cassert>
#include <cstdio>
#include "ASUSBcsBatchTrace.hpp"
using mach_vm_address_t=uintptr_t;
static bool gAsusBcsReady=true,gAsusBcsSubmitFrozen=false;
static uint32_t gRbLastStamp[64]={};static mach_vm_address_t gAsusBcsNofaultCopy;
static unsigned originalCalls,legacyCalls,chosen;
static void asusBcsSubmitEvent(uint32_t e,uint32_t,uint32_t,uint32_t){if(e==100)chosen++;}
constexpr uint64_t base=0xffff800001000000ull;
static uint8_t memory[0x1000];
static uint64_t copy(uint64_t a,uint64_t out,uint64_t n){if(a<base||a-base+n>sizeof(memory))return 0;memcpy((void*)out,memory+a-base,n);return n;}
static void original(void*,void*,void*,void*){originalCalls++;}
static void legacy(void*,void*,void*,void*){legacyCalls++;}
template<class T>void put(unsigned o,T v){memcpy(memory+o,&v,sizeof(v));}
'''
tail='''
int main(){auto reset=[](){memset(memory,0,sizeof(memory));originalCalls=legacyCalls=chosen=0;gAsusLegacyAttempted=false;gAsusBcsReady=true;gAsusBcsSubmitFrozen=false;
 gAsusFastCopyOriginal=(uintptr_t)original;gAsusLegacyCopyNative=(uintptr_t)legacy;gAsusBcsNofaultCopy=(uintptr_t)copy;gRbLastStamp[32]=2;
 put<uint64_t>(0xb8,base+0x600);put<uint64_t>(0x730,base+0x100);put<uint8_t>(0x140,2);put<uint32_t>(0x138,32);put<uint64_t>(0x120,base+0x200);
 put<uint8_t>(0x26c,2);put<uint32_t>(0x27c,6);put<uint8_t>(0x30c,2);put<uint8_t>(0x354,2);put<uint8_t>(0x3a0,4);
 put<uint32_t>(0x308,0x2e00);put<uint32_t>(0x350,0x2e00);put<uint64_t>(0x348,0x4033d000);
 put<uint64_t>(0x400,1);put<uint64_t>(0x408,1);put<uint64_t>(0x410,base+0x500);
 uint32_t xy[]={0,0,0x45340000,0x44ca8000,0,0,0x45340000,0x44ca8000};memcpy(memory+0x500,xy,32);
 };auto call=[](){asusBcsFastCopy((void*)base,(void*)(base+0x300),(void*)(base+0x400),nullptr);};
 reset();call();assert(legacyCalls==1&&!originalCalls&&chosen==1);call();assert(legacyCalls==1&&originalCalls==1);
 for(unsigned i=0;i<12;i++){reset();switch(i){case 0:memory[0x30c]=0;break;case 1:memory[0x354]=3;break;case 2:memory[0x3a0]=8;break;case 3:put<uint64_t>(0x300,4096);break;case 4:put<uint32_t>(0x32c,4);break;case 5:put<uint32_t>(0x374,4);break;case 6:put<uint32_t>(0x350,0x3000);break;case 7:put<uint64_t>(0x400,2);break;case 8:memory[0x508]^=1;break;case 9:gRbLastStamp[32]=3;break;case 10:gAsusBcsSubmitFrozen=true;break;case 11:put<uint32_t>(0x27c,7);break;}
 call();assert(originalCalls==1&&!legacyCalls&&!chosen);}
 puts("production wrapper scope, one-call routing, once-only and rejection guards: PASS");}
'''
p=Path('/private/tmp/asus-v9-test.cpp');p.write_text(head+core+tail);subprocess.run(['clang++','-std=c++17','-I'+str(r/'source/src/NootedGreen'),str(p),'-o','/private/tmp/asus-v9-test'],check=True);subprocess.run(['/private/tmp/asus-v9-test'],check=True)
