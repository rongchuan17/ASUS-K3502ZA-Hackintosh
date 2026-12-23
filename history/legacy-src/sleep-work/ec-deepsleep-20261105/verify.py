from pathlib import Path
import subprocess, json, struct, hashlib
R=Path(__file__).resolve().parent
source=(R/'candidate-source/kern_green.cpp').read_text()
helper=source.split('static void installAsusECDeepSleep',1)[1].split('void NGreen::processPatcher',1)[0]
helper='static void installAsusECDeepSleep'+helper
image=Path('/Users/a123456/Documents/ChatGPT/服务器/work/asus-sleep-audit-20261030/capture-channel-audit/late-stage-20261031/AppleACPIPlatform-KC-view.macho')
data=image.read_bytes(); off=32; windows=[]
va=0xffffff8001472ef2
for _ in range(struct.unpack_from('<I',data,16)[0]):
 cmd,size=struct.unpack_from('<II',data,off)
 if cmd==0x19:
  vm,vms,fo,fs=struct.unpack_from('<QQQQ',data,off+24)
  if vm<=va<vm+vms and va-vm+13<=fs: windows.append(data[fo+va-vm:fo+va-vm+13])
 off+=size
expected=bytes.fromhex('83 f8 03 72 54 41 c6 86 dc 01 00 00 01')
assert windows==[expected],windows
prefix=r'''
#include <cstdint>
#include <cstddef>
#include <cassert>
#include <cstring>
#include <string>
#include <vector>
using mach_vm_address_t=uintptr_t;
constexpr int KERN_SUCCESS=0;
bool enabled=false, deny=false, race=false; int solves=0, enables=0, disables=0; uint8_t mem[512];
std::vector<std::string> logs;
#define SYSLOG(tag, fmt, ...) logs.emplace_back(fmt)
bool checkKernelArgument(const char *s) {assert(std::string(s)=="-ngreenecdeepsleep");return enabled;}
struct KernelPatcher {
 enum class Error { NoError, Missing }; static constexpr int KernelID=0, kernelWriteLock=1;
 uintptr_t entry=0; Error error=Error::NoError;
 uintptr_t solveSymbol(int id,const char *s) {assert(id==KernelID);assert(std::string(s)=="__ZN23AppleACPIPlatformExpert23smcReadyNotifierHandlerEPvP9IOServiceP10IONotifier");++solves;return entry;}
 Error getError(){return error;} void clearError(){error=Error::NoError;}
};
struct MachInfo {static int setKernelWriting(bool on,int) {if(on){++enables;if(race)mem[0xA4+4]^=1;return deny?1:0;}++disables;return 0;}};
'''
suffix=r'''
int main(){
 const uint8_t expected[]={0x83,0xf8,3,0x72,0x54,0x41,0xc6,0x86,0xdc,1,0,0,1};
 int cases=0;
 auto reset=[&](){memset(mem,0xcc,sizeof(mem));memcpy(mem+0xA4,expected,sizeof(expected));enabled=true;deny=race=false;solves=enables=disables=0;logs.clear();};
 KernelPatcher p;
 reset();enabled=false;installAsusECDeepSleep(p);assert(solves==0&&enables==0&&logs.empty());++cases;
 reset();installAsusECDeepSleep(p);assert(enables==0&&!logs.empty());++cases;
 reset();p.entry=reinterpret_cast<uintptr_t>(mem);p.error=KernelPatcher::Error::Missing;installAsusECDeepSleep(p);assert(enables==0&&p.error==KernelPatcher::Error::NoError);++cases;
 for(size_t i=0;i<sizeof(expected);++i){reset();mem[0xA4+i]^=1;uint8_t before[512];memcpy(before,mem,512);installAsusECDeepSleep(p);assert(enables==0&&memcmp(before,mem,512)==0);++cases;}
 reset();deny=true;installAsusECDeepSleep(p);assert(mem[0xA6]==3&&enables==1&&disables==0);++cases;
 reset();race=true;installAsusECDeepSleep(p);assert(mem[0xA6]==3&&enables==1&&disables==1);++cases;
 reset();uint8_t before[512];memcpy(before,mem,512);installAsusECDeepSleep(p);before[0xA6]=1;assert(memcmp(before,mem,512)==0&&enables==1&&disables==1);assert(logs.back().find("applied")!=std::string::npos);++cases;
 enables=disables=0;installAsusECDeepSleep(p);assert(enables==0&&disables==0&&mem[0xA6]==1);++cases;
 return cases==20?0:1;
}
'''
(R/'test-patch.cpp').write_text(prefix+helper+suffix)
subprocess.run(['clang++','-std=c++17','-fsanitize=address,undefined','-g',str(R/'test-patch.cpp'),'-o',str(R/'test-patch')],check=True)
subprocess.run([str(R/'test-patch')],check=True)
proof={'image_sha256':hashlib.sha256(data).hexdigest(),'instruction_window':windows[0].hex(' '),'host_cases':20,'ASan_UBSan':True,'runtime_symbol_resolution_verified':False,'callback_timing_verified':False,'installed':False,'power_actions':[]}
(R/'patch-verification.json').write_text(json.dumps(proof,indent=2)+'\n')
print(json.dumps(proof))
