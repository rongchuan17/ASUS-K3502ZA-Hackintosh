"""Offline instruction-boundary audit of the saved on-disk disassembly.

This is not a general x86 relocator or a runtime patch verifier.
Records 5/6/14-byte alternatives; does not assume which Lilu jump was installed.
"""
import json
import re
import subprocess
from pathlib import Path

OUT = Path(__file__).resolve().parent / 'evidence'
TARGETS = {
    'framebuffer': [
        '__ZN21AppleIntelFramebuffer24setFramebufferPowerStateEj',
        '__ZN21AppleIntelFramebuffer17prepareToExitWakeEv',
        '__ZN21AppleIntelFramebuffer19prepareToEnterSleepEv',
        '__ZN21AppleIntelFramebuffer18prepareToExitSleepEv',
        '__ZN21AppleIntelFramebuffer18prepareToEnterWakeEv',
        '__ZN19AppleIntelPowerWell20disableDisplayEngineEv',
        '__ZN19AppleIntelPowerWell19enableDisplayEngineEv',
        '__ZN19AppleIntelPowerWell21hwSetPowerWellStatePGEbj',
        '__ZN19AppleIntelPowerWell22hwSetPowerWellStateAuxEbj',
        '__ZN19AppleIntelPowerWell22hwSetPowerWellStateDDIEbj',
    ],
    'accelerator': [
        '__ZN16IntelAccelerator19startGraphicsEngineEv',
        '__ZN16IntelAccelerator18stopGraphicsEngineEv',
        '__ZN16IntelAccelerator25populateResetRegisterListEv',
        '__ZN12IGScheduler514waitForGpuIdleEv',
        '__ZN16IntelAccelerator13SafeForceWakeEbj',
        '__ZN16IntelAccelerator26SafeForceWakeMultithreadedEbjj',
        # Prospective upper boundaries, not S2-installed PM hooks:
        '__ZN16IntelAccelerator15systemWillSleepEv',
        '__ZN16IntelAccelerator13systemDidWakeEv',
        # Withdrawn diagnostic controls, must never be reinstalled:
        '__ZN12IGScheduler515systemWillSleepEv',
        '__ZN12IGScheduler513systemDidWakeEv',
    ],
}
rows = []
for binary, targets in TARGETS.items():
    lines = (OUT / (binary + '.asm')).read_text().splitlines()
    functions, current = {}, None
    for line in lines:
        if line.endswith(':') and not line[0].isdigit():
            current = line[:-1]
            functions[current] = []
        elif current:
            m = re.match(r'^([0-9a-f]{16})\s+(.*)', line)
            if m:
                functions[current].append((int(m[1], 16), m[2]))
    for symbol in targets:
        ins = functions.get(symbol, [])
        if not ins:
            # Whole-section otool can decode an embedded jump table across the
            # next symbol's first byte. Restart decoding at the symbol itself.
            filename = 'AppleIntelTGLGraphics' if binary == 'accelerator' else 'AppleIntelTGLGraphicsFramebuffer'
            path = '/Library/Extensions/' + filename + '.kext/Contents/MacOS/' + filename
            p = subprocess.run(['otool', '-tvV', '-p', symbol, path], capture_output=True, text=True)
            active = False
            excerpt = []
            for line in p.stdout.splitlines():
                if line == symbol + ':':
                    active = True
                    continue
                if active and line.endswith(':'):
                    break
                if active:
                    m = re.match(r'^([0-9a-f]{16})\s+(.*)', line)
                    if m:
                        ins.append((int(m[1], 16), m[2]))
                        excerpt.append(line)
            (OUT / (binary + '-' + symbol + '.asm')).write_text(symbol + ':\n' + '\n'.join(excerpt))
        if not ins:
            rows.append({'binary': binary, 'symbol': symbol, 'missing': True})
            continue
        base = ins[0][0]
        row = {'binary': binary, 'symbol': symbol, 'address': hex(base), 'variants': {}}
        for minimum in [5, 6, 14]:
            selected = [(a, t) for a, t in ins if a - base < minimum]
            nxt = next((a for a, _ in ins if a - base >= minimum), None)
            hazards = []
            for a, t in selected:
                op = t.split()[0]
                if '%rip' in t or op.startswith('j') or op.startswith('call') or op.startswith('loop') or op.startswith('ret'):
                    hazards.append({'offset': hex(a - base), 'instruction': t})
            row['variants'][str(minimum)] = {
                'copied_bytes': nxt - base if nxt is not None else None,
                'instructions': [{'offset': hex(a - base), 'instruction': t} for a, t in selected],
                'hazards_requiring_manual_review': hazards,
                'no_position_dependent_instruction_in_copied_prefix': not hazards and nxt is not None,
            }
        rows.append(row)
(OUT / 'pm-prologue-audit.json').write_text(json.dumps({
    'scope': '20 named PM-related boundaries only, not every driver route; unpatched disk images, not live kernel memory',
    'jump_selection': 'Local Lilu 1.7.3 disassembly allows 5, 6, or 14 bytes; inspect actual installed jump before claiming safety',
    'results': rows,
}, ensure_ascii=False, indent=2))
for row in rows:
    print(row['symbol'], {n: v['copied_bytes'] if not v['hazards_requiring_manual_review'] else 'REVIEW'
                          for n, v in row.get('variants', {}).items()})
