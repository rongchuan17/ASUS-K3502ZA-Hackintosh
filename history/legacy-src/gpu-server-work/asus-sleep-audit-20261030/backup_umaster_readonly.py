#!/usr/bin/env python3
"""Read the UUID-selected, already-mounted UMaster EFI; write backup only here."""
import datetime
import hashlib
import json
import plistlib
import re
import shutil
import subprocess
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
UUID = '44850DE5-5A93-43B2-AAC9-C455AF6047E4'
stamp = datetime.datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S')
OUT = ROOT / ('umaster-baseline-' + stamp)
OUT.mkdir()

def command(name, args):
    r = subprocess.run(args, capture_output=True, timeout=40)
    (OUT/(name+'.txt')).write_bytes(r.stdout)
    (OUT/(name+'.stderr.txt')).write_bytes(r.stderr)
    if r.returncode:
        raise RuntimeError(name+' failed: '+r.stderr.decode(errors='replace')[:300])
    return r.stdout

def inventory(folder):
    result = {}
    for path in sorted(folder.rglob('*')):
        if path.is_symlink():
            raise RuntimeError('Unexpected symlink: '+str(path))
        if path.is_file():
            result[str(path.relative_to(folder))] = {
                'bytes': path.stat().st_size,
                'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    return result

def save(name, data):
    (OUT/name).write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n')

info = plistlib.loads(command('partition-info-before', ['/usr/sbin/diskutil','info','-plist',UUID]))
assert info['DiskUUID'].upper() == UUID and info.get('BusProtocol') == 'USB'
assert info.get('MountPoint'), 'No mounted source; do not mount or change it here'
source = Path(info['MountPoint'])/'EFI'
assert (source/'OC/config.plist').is_file()
before = inventory(source)
save('source-manifest-before.json', before)
target = OUT/'EFI'
shutil.copytree(source, target, copy_function=shutil.copyfile)
backup = inventory(target)
after = inventory(source)
save('backup-manifest.json', backup)
save('source-manifest-after.json', after)
assert before == backup == after, 'Source changed or backup mismatch; stop'
check = plistlib.loads(command('partition-info-after', ['/usr/sbin/diskutil','info','-plist',UUID]))
assert check['DiskUUID'] == info['DiskUUID'] and check['MountPoint'] == info['MountPoint']
config = plistlib.loads((target/'OC/config.plist').read_bytes())
args = config['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82']['boot-args']
loaded = command('loaded', ['/usr/bin/kmutil','showloaded','--list-only']).decode(errors='replace')
system = command('system', ['/usr/sbin/sysctl','kern.bootsessionuuid','kern.boottime','kern.bootargs']).decode(errors='replace')
command('pmset-custom', ['/usr/bin/pmset','-g','custom'])
binary = target/'OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'
binary_uuid_text = command('backup-binary-uuid', ['/usr/bin/dwarfdump','--uuid',str(binary)]).decode()
binary_uuid = re.search(r'UUID: ([A-F0-9-]+)',binary_uuid_text)[1]
enabled = [x for x in config['Kernel']['Add'] if x.get('Enabled')]
assert any(x['BundlePath'] == 'NootedGreen.kext' for x in enabled)
assert binary_uuid == 'FDC78ED0-A570-377B-ABE7-4048557E38ED'
assert binary_uuid in loaded
assert '-ngreenasusbcslegacy' in args.split()
assert '-ngreenasusbcsorder' not in args.split()
actual = next(x.partition(':')[2].strip() for x in system.splitlines() if x.startswith('kern.bootargs:'))
assert args.split() == actual.split(), 'Disk and running boot arguments differ; stop'
summary = {'captured_local':datetime.datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
    'partition_uuid':UUID,'device_at_capture':info['DeviceIdentifier'],
    'source':str(source),'backup':str(target),'files':len(before),
    'bytes':sum(x['bytes'] for x in before.values()),
    'all_files_match_before_backup_after':True,'ng_uuid':binary_uuid,
    'ng_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),
    'config_sha256':hashlib.sha256((target/'OC/config.plist').read_bytes()).hexdigest(),
    'disk_bootargs_match_running':True,'bcs_legacy_preserved':True,
    'enabled_kexts':[x['BundlePath'] for x in enabled],
    'efi_writes':[],'power_actions':[],
    'boot_source_limitation':'Matching disk binary and boot arguments; firmware path alone does not independently establish OpenCore origin.'}
save('verification.json',summary)
archive = shutil.make_archive(str(OUT/'UMaster-current-EFI-rollback'), 'zip', root_dir=OUT, base_dir='EFI')
archive = Path(archive)
save('archive.json',{'path':str(archive),'bytes':archive.stat().st_size,'sha256':hashlib.sha256(archive.read_bytes()).hexdigest()})
(ROOT/'latest-umaster-backup.txt').write_text(str(OUT)+'\n')
print(json.dumps({k:v for k,v in summary.items() if k not in ['enabled_kexts']},ensure_ascii=False,indent=2))
print('Archive:',archive)
