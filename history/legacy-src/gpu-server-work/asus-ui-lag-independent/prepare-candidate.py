"""Prepare exact-byte guards and isolated diagnostic source. Never installs."""
import difflib
import hashlib
import json
from pathlib import Path
import struct

root = Path(__file__).resolve().parent
binary = Path('/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics')
b = binary.read_bytes()
symbols = json.loads((root/'driver-symbols.json').read_text())
offset = 32
segments = []
uuid = None
for _ in range(struct.unpack_from('<I', b, 16)[0]):
    command, size = struct.unpack_from('<II', b, offset)
    if command == 0x19:
        va, length, file_offset = struct.unpack_from('<QQQ', b, offset+24)
        segments.append((va, length, file_offset))
    if command == 0x1b:
        uuid = b[offset+8:offset+24].hex()
    offset += size
assert uuid == 'ba3aa1c0fe6b33b39d8573f848394e3d'

def data(va, size):
    for base, length, file_offset in segments:
        if base <= va and va+size <= base+length:
            return b[file_offset+va-base:file_offset+va-base+size]
    raise ValueError(hex(va))

targets = [('Timeout', '__ZN19IGAccelEventMachine12eventTimeoutEi'),
           ('Active', '__ZN12IGScheduler517getActiveContextsE10IGHwCsTypePP17IGHardwareContextPyS3_'),
           ('Progress', '__ZN12IGScheduler516checkForProgressE10IGHwCsType')]
guards = {}
code = '''
namespace ASUSUiTimeoutDiag {
static void install(KernelPatcher &patcher,size_t index,mach_vm_address_t address,size_t size) {
    if (!asusPanelEnabled() || !checkKernelArgument("-ngreenasusdiag") ||
        !checkKernelArgument("-ngreenasusuitrace") || !gAsusBcsNofaultCopy) return;
'''
for short, symbol in targets:
    raw = data(symbols[symbol], 24)
    guards[symbol] = {'address': hex(symbols[symbol]), 'prefix': raw.hex()}
    code += f'    static const uint8_t guard{short}[] = {{{",".join(hex(x) for x in raw)}}};\n'
    code += f'    auto f{short}=patcher.solveSymbol(index,"{symbol}",address,size); patcher.clearError();\n'
code += '''
    auto vt=patcher.solveSymbol(index,"__ZTV12IGScheduler5",address,size); patcher.clearError();
    auto valid=[&](mach_vm_address_t p,size_t n) {
        return p>=address && n<=size && p-address<=size-n;
    };
    if (!valid(fTimeout,sizeof(guardTimeout)) || !valid(fActive,sizeof(guardActive)) ||
        !valid(fProgress,sizeof(guardProgress)) ||
        !valid(vt,0x1b0) || memcmp(reinterpret_cast<void *>(fTimeout),guardTimeout,sizeof(guardTimeout)) ||
        memcmp(reinterpret_cast<void *>(fActive),guardActive,sizeof(guardActive)) ||
        memcmp(reinterpret_cast<void *>(fProgress),guardProgress,sizeof(guardProgress))) return;
    schedulerVtable=vt+16;
    auto *root=IORegistryEntry::getRegistryRoot();
    auto *data=root?OSData::withBytesNoCopy(&buffer,sizeof(buffer)):nullptr;
    if (!data) return;
    bool published=root->setProperty("asus-ui-timeout-v1",data); data->release();
    if (!published) return;
    RouteRequestPlus routes[]={
        {"__ZN19IGAccelEventMachine12eventTimeoutEi",timeout,originalTimeout},
        {"__ZN12IGScheduler517getActiveContextsE10IGHwCsTypePP17IGHardwareContextPyS3_",active,originalActive},
        {"__ZN12IGScheduler516checkForProgressE10IGHwCsType",progress,originalProgress},
    };
    bool installed=RouteRequestPlus::routeAll(patcher,index,routes,address,size) && originalTimeout && originalActive && originalProgress;
    if (!installed) patcher.clearError();
    root->setProperty("asus-ui-timeout-installed",installed);
    root->setProperty("asus-ui-timeout-build","ui-timeout-v1-on-v9");
    __atomic_store_n(&ready,installed,__ATOMIC_RELEASE);
}
}
'''
(root/'candidate/src/NootedGreen/ASUSUiTimeoutInstall.hpp').write_text(code)
baseline = root.parent/'asus-bcs-legacy-v9/source/src/NootedGreen/kern_gen11.cpp'
original = baseline.read_text()
updated = original.replace('static mach_vm_address_t gAsusBcsNofaultCopy=0;',
    'static mach_vm_address_t gAsusBcsNofaultCopy=0;\n#include "ASUSUiTimeoutDiag.hpp"\n#include "ASUSUiTimeoutInstall.hpp"', 1)
needle = '            auto *batchRoot=IORegistryEntry::getRegistryRoot();'
assert updated.count(needle) == 1
updated = updated.replace(needle, '            ASUSUiTimeoutDiag::install(patcher,index,address,size);\n'+needle)
(root/'candidate/src/NootedGreen/kern_gen11.cpp').write_text(updated)
(root/'candidate.diff').write_text(''.join(difflib.unified_diff(original.splitlines(True),updated.splitlines(True),fromfile='v9/kern_gen11.cpp',tofile='candidate/kern_gen11.cpp')))
(root/'candidate-guards.json').write_text(json.dumps({'driver_uuid':uuid,'driver_sha256':hashlib.sha256(b).hexdigest(),'guards':guards},indent=2)+'\n')
print('Prepared guarded diagnostic; no EFI changes')
