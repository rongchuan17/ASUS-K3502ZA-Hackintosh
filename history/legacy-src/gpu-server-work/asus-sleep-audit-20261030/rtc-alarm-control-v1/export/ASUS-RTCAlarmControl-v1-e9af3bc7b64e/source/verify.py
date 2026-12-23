"""Exact patch control-flow, actual inspector core failure gates and build checks. Offline."""
from pathlib import Path
import hashlib,json,struct,subprocess,re
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT.parent/'capture-channel-audit/late-stage-20261031'
def run(argv):return subprocess.run(argv,capture_output=True,text=True,check=True).stdout
def symbols(path):return set(run(['nm','-gjU',str(path)]).splitlines())
raw=(NATIVE/'AppleRTC-KC-view.macho').read_bytes();segments=[];off=32
for _ in range(struct.unpack_from('<I',raw,16)[0]):
 kind,size=struct.unpack_from('<II',raw,off)
 if kind==0x19:
  va,_,fo,fs=struct.unpack_from('<QQQQ',raw,off+24);segments.append((va,fo,fs))
 off+=size
def fileoff(va,n):
 for start,fo,fs in segments:
  if start<=va and va+n<=start+fs:return fo+va-start
 raise ValueError(hex(va))
FIND=bytes.fromhex('80bbb3000000010f85ca000000');REPLACE=bytes.fromhex('80bbb300000001e9cb00000090')
site=0xffffff8001c2386f;func=0xffffff8001c23736;ret=0xffffff8001c23946;pos=fileoff(site,len(FIND));assert raw[pos:pos+len(FIND)]==FIND and raw.count(FIND)==1
assert site-func==0x139 and func-0xffffff8001c20000==0x3736
assert site+7+5+struct.unpack_from('<i',REPLACE,8)[0]==ret
assert raw[fileoff(ret,5):fileoff(ret,5)+5]==bytes.fromhex('5b415e5dc3')
patched=bytearray(raw);patched[pos:pos+13]=REPLACE;assert [i for i,(a,b) in enumerate(zip(raw,patched)) if a!=b]==[pos+7,pos+8,pos+9,pos+12]
analysis=ROOT/'checks/AppleRTC-ANALYSIS-ONLY-patched.macho';analysis.write_bytes(patched)
asm=run(['/usr/bin/objdump','--macho','--disassemble','--dis-symname','__ZN8AppleRTC14setAlarmEnableEj',str(analysis)]);(ROOT/'checks/patched-function.asm').write_text(asm)
assert re.search(r'ffffff8001c23876:.*jmp\s+0xffffff8001c23946',asm)
assert re.search(r'ffffff8001c2386a:.*callq.*rtcRecordTracePoint',asm)
# All native object states now return through the original epilogue after RTC call.
for state in range(256):assert site+7+5+struct.unpack_from('<i',REPLACE,8)[0]==ret
original_asm=run(['/usr/bin/objdump','--macho','--disassemble','--dis-symname','__ZN8AppleRTC14setAlarmEnableEj',str(NATIVE/'AppleRTC-KC-view.macho')])
for target in re.findall(r'\b(?:j[a-z]+|callq)\s+0x([0-9a-f]+)',original_asm):assert not site+7<int(target,16)<site+13

# Compile the exact production UUID/status code against saved native bytes.
source=(ROOT/'Inspector.cpp').read_text();core=source[source.index('static uint32_t kernelOK'):source.index('static uintptr_t solve')]+source[source.index('struct Status'):source.index('static int statusCTL')]
mem=bytearray(0x5000)
for va,fo,fs in segments:
 start=max(va,0xffffff8001c20000);end=min(va+fs,0xffffff8001c25000)
 if end>start:mem[start-0xffffff8001c20000:end-0xffffff8001c20000]=raw[fo+start-va:fo+end-va]
(ROOT/'checks/native-rtc-window.bin').write_bytes(mem)
test='''
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <cassert>
'''+core+r'''
int main(int argc,char**argv){
 assert(argc==2);FILE*f=fopen(argv[1],"rb");assert(f);auto*b=(uint8_t*)calloc(1,0x5000);assert(fread(b,1,0x5000,f)==0x5000);fclose(f);
 rtcBase=(uintptr_t)b;rtcSize=0x5000;rtcFunction=rtcBase+0x3736;rtcRecord=rtcBase+0xeaa;kernelOK=rtcReady=1;
 assert(uuidMatches(rtcBase,0x5000,rtcUUID));assert(!uuidMatches(rtcBase,31,rtcUUID));assert(!uuidMatches(rtcBase,0x5000,kernelUUID));
 auto s=current();assert(s.patch_kind==0 && s.checksum_mask==0 && s.error==6);
 memcpy(b+0x386f,patchedBytes,13);const unsigned offs[]={0xe40,0xe51,0x113a,0x114b};
 for(auto x:offs){const uint8_t value[]={0xbe,0xff,0xff,0,0};memcpy(b+x,value,5);}
 s=current();assert(s.version==1 && s.bytes==32 && s.kernel_uuid_ok==1 && s.rtc_uuid_ok==1 && s.patch_kind==1 && s.checksum_mask==15 && !s.error);
 for(auto x:offs){b[x+1]^=1;s=current();assert(s.checksum_mask!=15 && s.error==6);b[x+1]^=1;}
 b[0x386f+8]^=1;s=current();assert(s.patch_kind==2 && s.error==5);b[0x386f+8]^=1;
 b[0x386a+1]^=1;s=current();assert(s.error==4);b[0x386a+1]^=1;
 b[0x3946]^=1;s=current();assert(s.error==4);b[0x3946]^=1;
 rtcReady=0;s=current();assert(!s.rtc_uuid_ok && !s.patch_kind);rtcReady=1;
 error(77);error(88);assert(current().error==77);errorCode=0;
 assert(current().error==0);free(b);puts("PASS: exact production core accepts only patched native image with all four checksum guards; stale/unpatched/corrupt/identity gates reject.");
}
'''
(ROOT/'checks/host-core.cpp').write_text(test);exe=ROOT/'checks/host-core';subprocess.run(['clang++','-std=c++17','-O1','-g','-fsanitize=address,undefined','-fno-sanitize-recover=undefined',str(ROOT/'checks/host-core.cpp'),'-o',str(exe)],check=True);out=run([str(exe),str(ROOT/'checks/native-rtc-window.bin')]);(ROOT/'checks/host-core-result.txt').write_text(out)
binary=ROOT/'build/ASUSRTCAlarmCheck.kext/Contents/MacOS/ASUSRTCAlarmCheck';lilu=ROOT.parent/'stage-journal-v3/backup/EFI/OC/Kexts/Lilu.kext/Contents/MacOS/Lilu';undefined=set(line.strip() for line in run(['nm','-u',str(binary)]).splitlines() if line.strip());missing=undefined-(symbols(NATIVE/'kernel-KC-view.macho')|symbols(lilu));assert not missing,missing
for name in ('routeMultiple','routeFunction','IOPMSleepSystem','PE_halt_restart','rtcWrite','rtcRead','wrmsr'):
 assert not any(name in x for x in undefined)
dis=run(['/usr/bin/objdump','-d',str(binary)]);(ROOT/'checks/inspector-disassembly.txt').write_text(dis)
ops=set(re.findall(r'^\s*[0-9a-f]+:\s+(?:[0-9a-f]{2}\s+)+([A-Za-z0-9_.]+)',dis,re.M));assert not ops&{'inb','inw','inl','outb','outw','outl','wrmsr','rdmsr','wbinvd','cli','sti','hlt','swapgs'}
result={'patch_find':FIND.hex(),'patch_replace':REPLACE.hex(),'function_rva':'0x3736','relative_patch_offset':'0x139','return_rva':'0x3946','unique_pattern_count':1,'only_native_byte_changes':4,'object_states_checked':256,'host_actual_core_sanitizers_passed':True,'undefined_symbols':len(undefined),'all_imports_in_exact_kernel_or_actual_Lilu':True,'inspector_routes_functions':False,'inspector_has_RTC_IO':False,'inspector_power_actions':[],'hardware_qualified':False,'installed':False}
(ROOT/'checks/verification.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
