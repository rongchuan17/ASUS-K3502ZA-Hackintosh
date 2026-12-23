"""Offline exact-image checks, not a patcher or an installable candidate."""
from pathlib import Path
import hashlib
import json
import re
import subprocess
from macho_read import Image

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent
WORK = AUDIT.parent
fb = Image(WORK/'asus-upgrade-20261029/backup/Library/Extensions/AppleIntelTGLGraphicsFramebuffer.kext/Contents/MacOS/AppleIntelTGLGraphicsFramebuffer',
           'B96A8448-9D17-3F78-B76D-15A0B359A9A0')
ng = Image(AUDIT/'full-sleep-zero-v1/review-package/rollback/OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen',
           'B3665127-95AA-3C4A-8E14-FA46D01A8263')
source = AUDIT/'fb-timing-divguard-v1/project/src/NootedGreen/kern_gen11.cpp'
header = source.with_suffix('.hpp')
s = source.read_text()
assert '{"__ZN24AppleIntelBaseController15enableVDDForAuxEP14AppleIntelPort", releaseDoorbell}' in s
assert re.search(r'void\s+Gen11::releaseDoorbell\(\)\s*\{\s*\}', s)
assert 'static void releaseDoorbell();' in header.read_text()
assert 'ASUSFullSleep' not in s, 'Audit baseline, not the failed Sleep0 candidate'
checks = []
def exact(image, va, expected, meaning):
    actual = image.read(va, len(bytes.fromhex(expected)))
    assert actual.hex() == expected, (hex(va), actual.hex())
    checks.append({'image_uuid': image.uuid, 'va': hex(va), 'bytes': expected,
                   'meaning': meaning, 'passed': True})

exact(ng, 0x16aa0, '554889e55dc3', 'Actual routed baseline stub only saves/restores RBP and returns; EAX unchanged')
for call, compare in [(0x2e297, 0x2e29c), (0x42e56, 0x42e5b)]:
    checks.append(fb.call(call, 0x76db6))
    exact(fb, compare, '3dd60200e0', 'Native caller consumes 32-bit return and compares with kIOReturnTimeout')
exact(fb, 0x76dcc, '80bf1809000000740f', 'Controller+918 early bypass flag')
exact(fb, 0x76dea, '488bbf400c0000be04720c00', 'Read access manager from controller+C40 then PP_CONTROL C7204')
exact(fb, 0x76dfe, '498bbc24400c0000be00720c00', 'Read PP_STATUS C7200 through access manager')
exact(fb, 0x76e25, 'bb19000000', 'Power-cycle wait counter is 25, not unbounded')
exact(fb, 0x76e49, 'bf14000000e800000000ffcb75d3', 'Power-cycle wait sleeps 20ms and decrements loop counter')
exact(fb, 0x76ec6, '4183ce08498bbc24400c0000488b07be04720c004489f2ff9030010000', 'Native VDD force bit3 update via access-manager virtual write')
exact(fb, 0x76eed, '4180bc24620e0000007411', 'Native checks controller+E62 before selecting panel object')
exact(fb, 0x76eff, '498bbc24600d0000eb0231ff', 'Controller+D60 selected only if E62; otherwise RDI explicitly zeroed')
exact(fb, 0x76f18, '488b07488d35e7cc0800ff9068020000', 'Native next dereferences selected object without a null check in this path')
exact(fb, 0x76f53, 'bf14000000e80000000083c31481fb2c01000075d8', 'HPD wait has 20ms steps up to300ms')
exact(fb, 0x76f68, '41f68424580c0000040f85f6000000', 'After HPD timeout controller flag bit2 selects cold assertion path')
exact(fb, 0x76f86, '41bed60200e0', 'Non-asserting HPD timeout returns0xE00002D6')
exact(fb, 0x76eb4, '41beeb0200e0', 'Already-on/panel-on paths may return0xE00002EB')
exact(fb, 0x7705d, '4489f04883c4105b415c415e415f5dc3', 'Native returns R14D via EAX')
checks.append(fb.call(0x7706d, 0xefa31))
exact(fb, 0xefa31, '554889e548ff05bc860600', 'Cold target exists in exact native image')

# The machine-code witness executes only this six-byte user-mode function,
# copied from the actual audited baseline; it performs no I/O or kernel call.
stub = ng.read(0x16aa0, 6)
(HERE/'abi-stub.S').write_text(''' .text
 .globl _invoke_exact_baseline_stub
_invoke_exact_baseline_stub:
 pushq %rbp
 movq %rsp, %rbp
 movl %edi, %eax
 callq _exact_baseline_stub
 popq %rbp
 retq
_exact_baseline_stub:
 .byte ''' + ','.join(hex(x) for x in stub) + '\n')
(HERE/'abi-witness.cpp').write_text(r'''#include <cstdint>
#include <cstdio>
extern "C" std::uint32_t invoke_exact_baseline_stub(std::uint32_t);
int main() {
    const std::uint32_t seeds[] = {0,1,0xe00002d6,0xe00002eb,0xe00002c7,0xffffffff,0x12345678,0xdeadbeef};
    for (auto seed : seeds) {
        const auto observed = invoke_exact_baseline_stub(seed);
        if (observed != seed) return 1;
    }
    std::puts("{\"exact_stub_register_cases\":8,\"all_preserve_incoming_EAX\":true,\"hardware_accesses\":0,\"kernel_calls\":0}");
}
''')
argv = ['/usr/bin/clang++', '-arch', 'x86_64', '-std=c++17', '-O2', '-g',
        '-fsanitize=address,undefined', str(HERE/'abi-witness.cpp'), str(HERE/'abi-stub.S'),
        '-o', str(HERE/'abi-witness')]
p = subprocess.run(argv, capture_output=True, text=True)
(HERE/'abi-build.log').write_text(p.stdout+p.stderr)
assert p.returncode == 0
p = subprocess.run([str(HERE/'abi-witness')], capture_output=True, text=True)
(HERE/'abi-witness-output.txt').write_text(p.stdout+p.stderr)
assert p.returncode == 0
result = {'source': str(source), 'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
          'framebuffer_uuid': fb.uuid, 'framebuffer_sha256': hashlib.sha256(fb.data).hexdigest(),
          'baseline_NG_uuid': ng.uuid, 'baseline_NG_sha256': hashlib.sha256(ng.data).hexdigest(),
          'exact_checks': checks, 'machine_code_ABI_witness': json.loads(p.stdout),
          'return_contract_defect_confirmed': True, 'VDD_hardware_readiness_measured': False,
          'actual_last_sleep_VDD_call_proven': False, 'original_sleep_root_cause_proven': False,
          'blind_native_callthrough_approved': False,
          'blockers_to_native_reenable': ['Current object+C40 access-manager lifetime',
              'Panel provider E62/D60 preconditions', 'Cold HPD panic branch',
              'PPS sequence owner and VDD on/off pairing', 'Sleepable calling context'],
          'installable_candidate': False, 'physical_EFI_writes': [], 'power_actions': []}
(HERE/'native-contract-verification.json').write_text(json.dumps(result, indent=2)+'\n')
print(json.dumps({'exact_checks': len(checks), 'ABI_witness': result['machine_code_ABI_witness'],
                  'return_contract_defect_confirmed': True, 'installable_candidate': False}))
