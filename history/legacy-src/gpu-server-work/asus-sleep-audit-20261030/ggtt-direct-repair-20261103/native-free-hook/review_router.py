#!/usr/bin/env python3
"""Audit actual baseline EFI Lilu router; no target or EFI access."""
from pathlib import Path
import hashlib
import json
import re
import runpy
import subprocess
import tempfile

OUT = Path(__file__).resolve().parent
AUDIT = OUT.parents[1]
Image = runpy.run_path(str(AUDIT / 'aux-vdd-contract-audit-20261102/macho_read.py'))['Image']
LILU = AUDIT / 'actual-gpu-power-route-20261102/current-baseline-content-20261102-150349/backup/EFI/OC/Kexts/Lilu.kext/Contents/MacOS/Lilu'
original_hash = hashlib.sha256(LILU.read_bytes()).hexdigest()
assert original_hash == 'e3f00df5aca98c70363489292514f088ae3b667417c9c5afdd33799ff09390bd'
with tempfile.TemporaryDirectory(prefix='asus-lilu173-review-') as temporary:
    thin = Path(temporary) / 'Lilu-x86_64'
    subprocess.run(['xcrun', 'lipo', str(LILU), '-thin', 'x86_64', '-output', str(thin)], check=True)
    image = Image(thin, '38ACFA46-F60C-3795-B868-EF32F98C78ED')
asm = subprocess.check_output(['xcrun', 'otool', '-tvV', str(LILU)], text=True)
insn = {}
for line in asm.splitlines():
    m = re.match(r'^([0-9a-fA-F]{16})\s+([A-Za-z_.][\w.]*)\s*(.*?)\s*$', line)
    if m:
        insn[int(m[1], 16)] = {'mnemonic': m[2], 'operands': m[3]}

checks = []
def exact(address, mnemonic, operands, meaning):
    got = insn[address]
    assert got['mnemonic'] == mnemonic, (hex(address), got)
    assert got['operands'].split('##')[0].strip() == operands, (hex(address), got)
    checks.append({'address': hex(address), **got, 'meaning': meaning})

exact(0x3a59, 'callq', '0x23d0', 'Exported routeMultiple calls internal router')
exact(0x27fd, 'callq', '0x2960', 'Internal multiple router calls function router in non-force path')
exact(0x280c, 'testq', '%rax, %rax', 'Wrapper success is tested only for nonzero return')
exact(0x280f, 'jne', '0x2799', 'A nonzero return bypasses failed-wrap handling')
exact(0x2a58, 'movl', '$0xe, %esi', 'Long jump requires 14 bytes')
exact(0x2a9d, 'movl', '$0x6, %esi', 'Slotted jump requires 6 bytes')
exact(0x2aa5, 'movl', '$0x5, %edx', 'Short jump requires 5 bytes')
exact(0x2aaa, 'cmovneq', '%rsi, %rdx', 'Select absolute/slotted size for trampoline')
exact(0x2abc, 'callq', '0x34e0', 'Function router builds trampoline')
exact(0x35a5, 'cmpq', '%r15, %rbx', 'Decoder accumulates whole instructions until minimum length')
exact(0x35a8, 'jb', '0x3560', 'Decode more instructions when accumulated length below minimum')
exact(0x2ad9, 'movq', '%r15, (%rax)', 'Original wrapper pointer assigned before native entry write')
exact(0x2d1e, 'callq', '__ZN8MachInfo16setKernelWritingEbP13_IOSimpleLock', 'Later native entry write-protection preparation can fail')
exact(0x2d29, 'je', '0x2d7b', 'Zero status skips protection-error path')
exact(0x2d4b, 'movl', '$0x8, 0x7c(%rax)', 'Protection failure sets patcher error 8')
exact(0x2d67, 'movl', '$0x16, %r15d', 'Protection failure returns nonzero EINVAL 22')
exact(0x33f9, 'movq', '%r15, %rax', 'Return selected wrapper/error value')

free = json.loads((OUT / 'verification.json').read_text())
lengths = [x['length'] for x in free['instructions']]
prefixes = []
for minimum in [5, 6, 14]:
    copied = count = 0
    for length in lengths:
        copied += length
        count += 1
        if copied >= minimum:
            break
    assert copied in [5, 6, 16]
    prefixes.append({'minimum_jump_bytes': minimum, 'relocated_bytes': copied,
                     'whole_instructions': count, 'resume_address': hex(0x7c5d8 + copied),
                     'RIP_relative_or_control_transfer': False})

kept = [line for line in asm.splitlines()
        if re.match(r'^[0-9a-fA-F]{16}\s', line)
        and (0x23d0 <= int(line[:16], 16) < 0x3860
             or 0x3a40 <= int(line[:16], 16) < 0x3a64)]
(OUT / 'lilu173-routing.asm').write_text('\n'.join(kept) + '\n')
result = {'passed': True,
          'image': {'path': str(LILU), 'uuid': image.uuid,
                    'sha256': original_hash, 'x86_64_slice_sha256': hashlib.sha256(image.data).hexdigest(), 'version': '1.7.3'},
          'checks': checks, 'prefixes': prefixes,
          'API_acceptance_requirement': 'Clear preexisting patcher error; require routeAll success, patcher.getError()==NoError, and a nonzero original wrapper pointer.',
          'limits': ['This verifies the actual baseline binary mechanism statically, not a live hook installation.',
                     'Known direct-edge interior and symbol scans apply to the full 16-byte native prefix and therefore to each allowed shorter prefix.',
                     'The return jump must preserve flags for the 16-byte relocation; 5-byte and 6-byte relocations resume before the native test.',
                     'The API acceptance requirement covers the identified post-wrapper protection-failure path. No generic readback of external jump slots is added.',
                     'Object lifetime, custom cohort freshness, native GTT mutation, and power-state readiness require separate evidence.'],
          'EFI_writes': [], 'power_actions': []}
(OUT / 'router-verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({'passed': True, 'native_checks': len(checks), 'relocated_prefixes': prefixes}, ensure_ascii=False))
