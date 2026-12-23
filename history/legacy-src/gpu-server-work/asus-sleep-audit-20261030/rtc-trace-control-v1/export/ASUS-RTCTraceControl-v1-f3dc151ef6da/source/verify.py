"""Offline checks of exact call removal and the actual production inspector core."""
from pathlib import Path
import hashlib
import json
import re
import struct
import subprocess
import uuid

ROOT = Path(__file__).resolve().parent
NATIVE = ROOT.parent / 'capture-channel-audit/late-stage-20261031'


def run(argv):
    return subprocess.run(argv, capture_output=True, text=True, check=True).stdout


raw = (NATIVE / 'AppleRTC-KC-view.macho').read_bytes()
segments, off, image_uuid = [], 32, None
for _ in range(struct.unpack_from('<I', raw, 16)[0]):
    kind, size = struct.unpack_from('<II', raw, off)
    if kind == 0x19:
        va, _, fo, fs = struct.unpack_from('<QQQQ', raw, off + 24)
        segments.append((va, fo, fs))
    elif kind == 0x1b:
        image_uuid = str(uuid.UUID(bytes=raw[off + 8:off + 24])).upper()
    off += size
assert image_uuid == '0774141D-5C4D-3358-9664-E597F882147A'


def fileoff(va, n):
    for start, fo, fs in segments:
        if start <= va and va + n <= start + fs:
            return fo + va - start
    raise ValueError(hex(va))


base, func, call, record = 0xffffff8001c20000, 0xffffff8001c23736, 0xffffff8001c2386a, 0xffffff8001c20eaa
site = call - 12
find = bytes.fromhex('4889df31f631d2b91f000000e83bd6ffff80bbb3000000010f85ca000000')
replace = find[:12] + b'\x90' * 5 + find[17:]
pos = fileoff(site, len(find))
assert raw[pos:pos + len(find)] == find and raw.count(find) == 1
assert func - base == 0x3736 and call - func == 0x134
assert call + 5 + struct.unpack_from('<i', raw, fileoff(call, 5) + 1)[0] == record
patched = bytearray(raw)
patched[pos:pos + len(find)] = replace
changed = [i for i, (a, b) in enumerate(zip(raw, patched)) if a != b]
assert changed == list(range(fileoff(call, 5), fileoff(call, 5) + 5))
assert patched[fileoff(call + 5, 0x10b):fileoff(call + 5, 0x10b) + 0x10b] == raw[fileoff(call + 5, 0x10b):fileoff(call + 5, 0x10b) + 0x10b]
analysis = ROOT / 'checks/AppleRTC-ANALYSIS-ONLY-patched.macho'
analysis.write_bytes(patched)
asm = run(['/usr/bin/objdump', '--macho', '--disassemble', '--dis-symname', '__ZN8AppleRTC14setAlarmEnableEj', str(analysis)])
(ROOT / 'checks/patched-function.asm').write_text(asm)
for address in range(call, call + 5):
    assert re.search(rf'{address:x}:\s+90\s+nop', asm)
assert re.search(r'ffffff8001c23876:.*jne\s+0xffffff8001c23946', asm)
assert re.search(r'ffffff8001c238d2:.*callq.*setupDateTimeAlarm', asm)
assert re.search(r'ffffff8001c23922:.*jmp.*rtcRecordTracePoint', asm)
original_asm = run(['/usr/bin/objdump', '--macho', '--disassemble', '--dis-symname', '__ZN8AppleRTC14setAlarmEnableEj', str(NATIVE / 'AppleRTC-KC-view.macho')])
for target in re.findall(r'\b(?:j[a-z]+|callq)\s+0x([0-9a-f]+)', original_asm):
    assert not call < int(target, 16) < call + 5

# Check the caller consumes neither the return value nor flags from this void call.
acpi = (NATIVE / 'AppleACPIPlatform-KC-view.macho').read_bytes()
assert bytes.fromhex('ff907008000041f60708') in acpi

source = (ROOT / 'Inspector.cpp').read_text()
core = source[source.index('static uint32_t kernelOK'):source.index('static uintptr_t solve')] + source[source.index('struct Status'):source.index('static int statusCTL')]
mem = bytearray(0x5000)
for va, fo, fs in segments:
    start, end = max(va, base), min(va + fs, base + len(mem))
    if end > start:
        mem[start - base:end - base] = raw[fo + start - va:fo + end - va]
(ROOT / 'checks/native-rtc-window.bin').write_bytes(mem)
test = '''
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <cassert>
''' + core + r'''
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
'''
(ROOT / 'checks/host-core.cpp').write_text(test)
exe = ROOT / 'checks/host-core'
subprocess.run(['clang++', '-std=c++17', '-O1', '-g', '-fsanitize=address,undefined', '-fno-sanitize-recover=undefined', str(ROOT / 'checks/host-core.cpp'), '-o', str(exe)], check=True)
host_output = run([str(exe), str(ROOT / 'checks/native-rtc-window.bin')])
(ROOT / 'checks/host-core-result.txt').write_text(host_output)
binary = ROOT / 'build/ASUSRTCTraceCheck.kext/Contents/MacOS/ASUSRTCTraceCheck'
lilu = ROOT.parent / 'stage-journal-v3/backup/EFI/OC/Kexts/Lilu.kext/Contents/MacOS/Lilu'
undefined = set(s.strip() for s in run(['nm', '-u', str(binary)]).splitlines() if s.strip())
available = set(run(['nm', '-gjU', str(NATIVE / 'kernel-KC-view.macho')]).splitlines()) | set(run(['nm', '-gjU', str(lilu)]).splitlines())
assert not undefined - available
for name in ('routeMultiple', 'routeFunction', 'IOPMSleepSystem', 'PE_halt_restart', 'rtcWrite', 'rtcRead', 'wrmsr'):
    assert not any(name in s for s in undefined)
dis = run(['/usr/bin/objdump', '-d', str(binary)])
(ROOT / 'checks/inspector-disassembly.txt').write_text(dis)
ops = set(re.findall(r'^\s*[0-9a-f]+:\s+(?:[0-9a-f]{2}\s+)+([A-Za-z0-9_.]+)', dis, re.M))
assert not ops & {'inb', 'inw', 'inl', 'outb', 'outw', 'outl', 'wrmsr', 'rdmsr', 'wbinvd', 'cli', 'sti', 'hlt', 'swapgs'}
result = {'patch_find': find.hex(), 'patch_replace': replace.hex(), 'function_rva': '0x3736',
          'pattern_relative_offset': hex(site - func), 'call_relative_offset': '0x134', 'call_rva': '0x386a',
          'unique_pattern_count': 1, 'only_native_byte_changes': 5, 'native_late1F_call_removed': True,
          'native_alarm_branch_unchanged': True, 'other_trace_calls_unchanged': True,
          'source_rtc_uuid': image_uuid, 'source_rtc_sha256': hashlib.sha256(raw).hexdigest(),
          'host_actual_core_sanitizers_passed': True, 'undefined_symbols': len(undefined),
          'all_imports_in_exact_kernel_or_actual_Lilu': True, 'inspector_routes_functions': False,
          'inspector_has_RTC_IO': False, 'inspector_power_actions': [], 'hardware_qualified': False, 'installed': False}
(ROOT / 'checks/verification.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result))
