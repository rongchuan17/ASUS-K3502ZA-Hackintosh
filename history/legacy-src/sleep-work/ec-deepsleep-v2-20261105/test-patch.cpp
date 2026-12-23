
#include <cstdint>
#include <cstddef>
#include <cassert>
#include <cstring>
#include <string>
#include <vector>
using mach_vm_address_t=uintptr_t;
constexpr int KERN_SUCCESS=0;
bool enabled=false, deny=false, race=false, restoreDeny=false; int solves=0, enables=0, disables=0; uint8_t mem[512];
std::vector<std::string> logs;
#define SYSLOG(tag, fmt, ...) logs.emplace_back(fmt)
bool checkKernelArgument(const char *s) {assert(std::string(s)=="-ngreenecdeepsleep");return enabled;}
struct KernelPatcher {
 enum class Error { NoError, Missing }; static constexpr int KernelID=0, kernelWriteLock=1;
 uintptr_t entry=0; Error error=Error::NoError;
 uintptr_t solveSymbol(int id,const char *s) {assert(id==7);assert(std::string(s)=="__ZN23AppleACPIPlatformExpert23smcReadyNotifierHandlerEPvP9IOServiceP10IONotifier");++solves;return entry;}
 Error getError(){return error;} void clearError(){error=Error::NoError;}
};
struct MachInfo {static int setKernelWriting(bool on,int) {if(on){++enables;if(race)mem[0xA4+4]^=1;return deny?1:0;}++disables;return restoreDeny?1:0;}};

std::string state; void publishAsusECDeepSleepState(const char *s){state=s;}
static void installAsusECDeepSleep(KernelPatcher &patcher, size_t index, mach_vm_address_t address, size_t size) {
	if (!checkKernelArgument("-ngreenecdeepsleep")) return;
	const auto entry = patcher.solveSymbol(index,
		"__ZN23AppleACPIPlatformExpert23smcReadyNotifierHandlerEPvP9IOServiceP10IONotifier");
	const auto error = patcher.getError();
	patcher.clearError();
	if (!entry || error != KernelPatcher::Error::NoError) {
		publishAsusECDeepSleepState("symbol-unresolved");
		SYSLOG("ngreen", "ASUS EC deep sleep: skipped (symbol unresolved, error=%d)", static_cast<int>(error));
		return;
	}
	// Validate the complete window inside the notified kext before dereferencing.
	if (!address || entry < address || size < 0xA4 + 13 || entry - address > size - (0xA4 + 13)) {
		publishAsusECDeepSleepState("symbol-out-of-range");
		return;
	}
	// +0xA4: cmp eax,3; jb +0x54; mov byte [r14+0x1dc],1.
	static const uint8_t expected[] = {0x83, 0xf8, 0x03, 0x72, 0x54,
		0x41, 0xc6, 0x86, 0xdc, 0x01, 0x00, 0x00, 0x01};
	auto *site = reinterpret_cast<volatile uint8_t *>(entry + 0xA4);
	for (size_t i = 0; i < sizeof(expected); ++i) {
		if (site[i] != expected[i]) {
			publishAsusECDeepSleepState("byte-mismatch");
			SYSLOG("ngreen", "ASUS EC deep sleep: skipped (byte mismatch at +0x%lx: %02x)",
				static_cast<unsigned long>(0xA4 + i), static_cast<unsigned>(site[i]));
			return;
		}
	}
	if (MachInfo::setKernelWriting(true, KernelPatcher::kernelWriteLock) != KERN_SUCCESS) {
		publishAsusECDeepSleepState("write-access-denied");
		SYSLOG("ngreen", "ASUS EC deep sleep: skipped (kernel write access denied)");
		return;
	}
	// Recheck under the write lock, then change only the comparison immediate.
	bool matches = true;
	for (size_t i = 0; i < sizeof(expected); ++i)
		if (site[i] != expected[i]) matches = false;
	if (matches) site[2] = 0x01;
	const auto restore = MachInfo::setKernelWriting(false, KernelPatcher::kernelWriteLock);
	if (restore != KERN_SUCCESS) {
		publishAsusECDeepSleepState("write-protection-restore-error");
		SYSLOG("ngreen", "ASUS EC deep sleep: ERROR restoring kernel write protection (%d)", restore);
		return;
	}
	if (!matches || site[2] != 0x01) {
		publishAsusECDeepSleepState("locked-recheck-or-readback-failed");
		SYSLOG("ngreen", "ASUS EC deep sleep: skipped/failed (locked recheck or readback)");
		return;
	}
	publishAsusECDeepSleepState("applied");
	SYSLOG("ngreen", "ASUS EC deep sleep: applied cmp Generation>=3 -> >=1 (entry+0xA4); callback execution unverified");
}


int main(){
 const uint8_t expected[]={0x83,0xf8,3,0x72,0x54,0x41,0xc6,0x86,0xdc,1,0,0,1};
 int cases=0;
 auto reset=[&](){memset(mem,0xcc,sizeof(mem));memcpy(mem+0xA4,expected,sizeof(expected));enabled=true;deny=race=restoreDeny=false;state.clear();solves=enables=disables=0;logs.clear();};
 KernelPatcher p;
 reset();enabled=false;installAsusECDeepSleep(p,7,reinterpret_cast<uintptr_t>(mem),sizeof(mem));assert(solves==0&&enables==0&&logs.empty());++cases;
 reset();installAsusECDeepSleep(p,7,reinterpret_cast<uintptr_t>(mem),sizeof(mem));assert(enables==0&&!logs.empty());++cases;
 reset();p.entry=reinterpret_cast<uintptr_t>(mem);p.error=KernelPatcher::Error::Missing;installAsusECDeepSleep(p,7,reinterpret_cast<uintptr_t>(mem),sizeof(mem));assert(enables==0&&p.error==KernelPatcher::Error::NoError);++cases;
 for(size_t i=0;i<sizeof(expected);++i){reset();mem[0xA4+i]^=1;uint8_t before[512];memcpy(before,mem,512);installAsusECDeepSleep(p,7,reinterpret_cast<uintptr_t>(mem),sizeof(mem));assert(enables==0&&memcmp(before,mem,512)==0);++cases;}
 reset();deny=true;installAsusECDeepSleep(p,7,reinterpret_cast<uintptr_t>(mem),sizeof(mem));assert(mem[0xA6]==3&&enables==1&&disables==0);++cases;
 reset();race=true;installAsusECDeepSleep(p,7,reinterpret_cast<uintptr_t>(mem),sizeof(mem));assert(mem[0xA6]==3&&enables==1&&disables==1);++cases;
 reset();uint8_t before[512];memcpy(before,mem,512);installAsusECDeepSleep(p,7,reinterpret_cast<uintptr_t>(mem),sizeof(mem));before[0xA6]=1;assert(memcmp(before,mem,512)==0&&enables==1&&disables==1);assert(logs.back().find("applied")!=std::string::npos);++cases;
 enables=disables=0;installAsusECDeepSleep(p,7,reinterpret_cast<uintptr_t>(mem),sizeof(mem));assert(enables==0&&disables==0&&mem[0xA6]==1);++cases;
 for(int i=0;i<6;++i){
 reset();const auto addr=reinterpret_cast<uintptr_t>(mem);p.entry=addr;
 uintptr_t start=addr;size_t bytes=sizeof(mem);
 if(i==0)start=0;if(i==1)start=addr+1;if(i==2)bytes=0;if(i==3)bytes=0xA4+12;
 if(i==4)p.entry=addr+sizeof(mem)-0xA4-12;
 if(i==5)p.entry=UINTPTR_MAX;
 installAsusECDeepSleep(p,7,start,bytes);assert(state=="symbol-out-of-range"&&enables==0&&mem[0xA6]==3);++cases;
 }
 reset();p.entry=reinterpret_cast<uintptr_t>(mem);restoreDeny=true;installAsusECDeepSleep(p,7,reinterpret_cast<uintptr_t>(mem),sizeof(mem));assert(state=="write-protection-restore-error"&&enables==1&&disables==1);++cases;
 return cases==27?0:1;
}
