"""Pinned native late-WillSleep audit. No hardware query, code loading, or EFI writes."""
from pathlib import Path
import ast
import hashlib
import json
import struct
import subprocess
import uuid

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent
helper = AUDIT / 'worker-pm-repair-20261103/pm-binding/audit.py'
tree = ast.parse(helper.read_text())
mach_class = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'Mach')
exec(compile(ast.Module(body=[mach_class], type_ignores=[]), str(helper), 'exec'))
tgl = Mach(AUDIT.parent / 'asus-upgrade-20261029/backup/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics')
acc = Mach(AUDIT / 'worker-pm-audit-20261031/IOAcceleratorFamily2-ANALYSIS-ONLY-KC-view.macho')
assert tgl.uuid == 'BA3AA1C0-FE6B-33B3-9D85-73F848394E3D'
assert acc.uuid == '6C4A16B1-66DC-3A8B-9F0B-D3E027B16EB1'
checks = []


def sig(m, va, expected, meaning):
    raw = m.read(va, len(bytes.fromhex(expected)))
    assert raw.hex() == expected, (hex(va), raw.hex())
    checks.append({'image_uuid': m.uuid, 'va': hex(va), 'bytes': expected, 'meaning': meaning})


def call(m, va, target, meaning):
    assert m.call(va) == target
    checks.append({'image_uuid': m.uuid, 'va': hex(va), 'target': hex(target), 'meaning': meaning})


sig(tgl, 0x39148, 'ffa028010000', 'scheduler5 WillSleep tail-dispatches base scheduler virtual slot128')
sig(tgl, 0x5684d, '488bbf40040000', 'base scheduler takes its +440 lock')
sig(tgl, 0x56863, 'ff9018020000', 'base scheduler cancels native timer through slot218')
sig(tgl, 0x56873, 'ff9058010000', 'base scheduler disables native event source through slot158')
sig(tgl, 0x56879, '48c7835004000000000000', 'base scheduler clears +450')
sig(tgl, 0x4ab28, 'be2b000000', 'bridge WillSleep passes reason 0x2b')
call(tgl, 0x4ab2d, 0x15db0, 'bridge WillSleep calls finishAllStamps')
sig(tgl, 0x4ab32, '4889df4883c4085b5d', 'bridge does not inspect finishAllStamps return before epilogue')
assert tgl.read(0x4ab3b, 1) == b'\xe9'
assert 0x4ab40 + struct.unpack('<i', tgl.read(0x4ab3c, 4))[0] == 0x4a69a
checks.append({'image_uuid': tgl.uuid, 'va': '0x4ab3b', 'target': '0x4a69a', 'meaning': 'bridge tail-dispatches disable'})
call(tgl, 0x4a6c0, 0x15db0, 'bridge disable repeats finishAllStamps')
sig(tgl, 0x4a763, 'ff90a8010000', 'bridge disable calls scheduler slot1a8')
assert tgl.pointer(0xd3940 + 16 + 0x1a8) == 0x38e48
checks.append({'image_uuid': tgl.uuid, 'vtable': 'IGScheduler5', 'object_slot': '0x1a8', 'target': '0x38e48', 'meaning': 'exact local vtable target is disableInterrupts'})
sig(acc, 0x14b956d0, 'ff9050010000', 'Fast finishAllStamps iterates finishStamp virtual slot150')
sig(acc, 0x14b956d6, '83f8ff', 'Fast finishAllStamps preserves -1 failure semantics')
sig(acc, 0x14b95601, 'ff9038020000', 'finishStamp delegates its wait/finish operation through slot238')
assert acc.call(0x14b95618) in acc.symbols
assert '__ZN20IOAccelEventMachine226handleFinishChannelRestartEiij' in acc.symbols[acc.call(0x14b95618)]
checks.append({'image_uuid': acc.uuid, 'va': '0x14b95618', 'meaning': 'nonzero finish result enters channel-restart handler and retries'})
sig(acc, 0x14ba61cf, 'ff90d8090000', 'outer true WillSleep calls native inner WillSleep under accelerator +88')
sig(acc, 0x14ba6216, '83c801', 'outer WillSleep sets sleeping bit0 after inner returns')
call(acc, 0x14ba627c, 0x10018, 'outer WillSleep releases accelerator +88 before returning')
sig(tgl, 0x4c515, 'f680780c000002', 'local stamp submission tests accelerator enabled bit1, not sleeping bit0')

tool = '/Library/Developer/CommandLineTools/usr/bin/llvm-objdump'
symbols = [
    (tgl, '__ZN12IGScheduler515systemWillSleepEv'),
    (tgl, '__ZN11IGScheduler15systemWillSleepEv'),
    (tgl, '__ZN12IGScheduler514waitForGpuIdleEv'),
    (tgl, '__ZN17IGInterruptBridge15systemWillSleepEv'),
    (tgl, '__ZN17IGInterruptBridge7disableEv'),
    (tgl, '__ZN19IGAccelEventMachine15finishAllStampsEj'),
    (tgl, '__ZN12IGScheduler54pushEP17IGHardwareContextjjbb'),
    (acc, '__ZN24IOAccelEventMachineFast215finishAllStampsEv'),
    (acc, '__ZN24IOAccelEventMachineFast211finishStampEi'),
]
parts = []
for image, symbol in symbols:
    argv = [tool, '--macho', '-d', '--dis-symname', symbol, str(image.path)]
    p = subprocess.run(argv, capture_output=True, text=True, check=True, timeout=45)
    assert symbol + ':' in p.stdout
    parts.append(p.stdout)
assembly = HERE / 'late-willsleep-native.asm'
assembly.write_text('\n'.join(parts))
result = {'checks': checks, 'fixed_checks': len(checks),
          'input_sha256': {str(m.path): hashlib.sha256(m.data).hexdigest() for m in [tgl, acc]},
          'assembly_sha256': hashlib.sha256(assembly.read_bytes()).hexdigest(),
          'post_outer_WillSleep_proves_GPU_idle': False,
          'finishAllStamps_return_checked_by_bridge': False,
          'all_GGTT0_consumers_and_writers_closed_proven': False,
          'all_submission_callers_follow_sleeping_bit_and_accelerator_lock_proven': False,
          'known_local_submission_guard': 'stamp path tests enabled bit1; upstream caller serialization must be separately proved',
          'limits': ['Exact local paths and finite virtual slot checks only; not a complete native call graph.',
                     'finishStamp has an indirect wait/finish operation; no claim that finishAllStamps never waits.',
                     'Even successful stamp draining does not establish all display fetches/GGTT writers idle.',
                     'Closing a CPU V71 gate is not a GPU/PM barrier.'],
          'PM_binding_added': False, 'EFI_writes': [], 'power_actions': []}
(HERE / 'verification.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({k: result[k] for k in ['fixed_checks', 'post_outer_WillSleep_proves_GPU_idle', 'all_GGTT0_consumers_and_writers_closed_proven', 'PM_binding_added']}))
