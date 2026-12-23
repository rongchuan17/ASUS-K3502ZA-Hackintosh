"""Read-only baseline collection. Writes only alongside this script; no power actions."""
import datetime
import hashlib
import json
import plistlib
import subprocess
from pathlib import Path
from zoneinfo import ZoneInfo

OUT = Path(__file__).resolve().parent / 'evidence'
OUT.mkdir(exist_ok=True)

def run(name, argv):
    p = subprocess.run(argv, capture_output=True)
    (OUT / (name + '.txt')).write_bytes(p.stdout + b'\nSTDERR:\n' + p.stderr)
    return {'returncode': p.returncode, 'stdout': p.stdout.decode(errors='replace'),
            'stderr': p.stderr.decode(errors='replace')}

data = {'captured_local': datetime.datetime.now(ZoneInfo('America/Los_Angeles')).isoformat()}
for name, argv in {
    'boot': ['sysctl', 'kern.boottime', 'kern.bootargs', 'kern.bootsessionuuid'],
    'loaded': ['kmutil', 'showloaded', '--list-only'],
    'pmset-custom': ['pmset', '-g', 'custom'],
    'assertions': ['pmset', '-g', 'assertions'],
    'os': ['sw_vers'],
    'oc-volume': ['diskutil', 'info', '/Volumes/OC'],
    'accelerator-current': ['ioreg', '-r', '-c', 'IntelAccelerator', '-l'],
}.items():
    data[name] = run(name, argv)

for name, node in [('chosen-selected', 'chosen'), ('options-selected', 'options')]:
    p = subprocess.run(['ioreg', '-a', '-p', 'IODeviceTree', '-n', node, '-r', '-d', '1'], capture_output=True)
    if p.returncode == 0:
        entries = plistlib.loads(p.stdout)
        selected = {}
        for entry in entries:
            for k, v in entry.items():
                if any(s in k.lower() for s in ['boot', 'opencore', 'path']) and k != 'IOProgressBackbuffer':
                    selected[k] = {'hex': v.hex()} if isinstance(v, bytes) else v
        data[name] = selected
    else:
        data[name] = {'returncode': p.returncode, 'stderr': p.stderr.decode(errors='replace')}

oc = Path('/Volumes/OC/EFI/OC')
config = plistlib.loads((oc / 'config.plist').read_bytes())
data['enabled-kernel-add'] = [x for x in config['Kernel']['Add'] if x.get('Enabled')]
data['enabled-acpi-add'] = [x for x in config['ACPI']['Add'] if x.get('Enabled')]
paths = [oc / 'config.plist', oc / 'OpenCore.efi',
         oc / 'Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen',
         oc / 'Kexts/Lilu.kext/Contents/MacOS/Lilu',
         Path('/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics'),
         Path('/Library/Extensions/AppleIntelTGLGraphicsFramebuffer.kext/Contents/MacOS/AppleIntelTGLGraphicsFramebuffer'),
         Path(__file__).resolve().parent.parent / 'sleepdiag-s2-project/src/NootedGreen/kern_gen11.cpp',
         Path(__file__).resolve().parent.parent / 'sleepdiag-s2-project/build/NootedGreen.kext/Contents/MacOS/NootedGreen']
data['files'] = []
for path in paths:
    row = {'path': str(path), 'exists': path.is_file()}
    if path.is_file():
        row['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
        if path.suffix not in ['.plist', '.cpp']:
            p = subprocess.run(['dwarfdump', '--uuid', str(path)], capture_output=True, text=True)
            row['uuid_output'] = p.stdout.strip()
    data['files'].append(row)
(OUT / 'baseline.json').write_text(json.dumps(data, ensure_ascii=False, indent=2))
print('Saved baseline.json; loaded NootedGreen:')
print('\n'.join(x for x in data['loaded']['stdout'].splitlines() if 'NootedGreen' in x))
