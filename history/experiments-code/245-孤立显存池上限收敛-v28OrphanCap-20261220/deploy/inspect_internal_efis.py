"""Read-only inspection of all internal EFI partitions (disk0s1, disk0s7, disk0s9)."""
import hashlib
import os
from pathlib import Path
import plistlib
import subprocess as sp
import tempfile
import time

DU = '/usr/sbin/diskutil'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect_part(dev):
    info = plistlib.loads(sp.check_output([DU, 'info', '-plist', dev]))
    print(f'=== {dev} (Vol={info.get("VolumeName")!r}, DiskUUID={info.get("DiskUUID")}, VolUUID={info.get("VolumeUUID")}) ===')
    if info.get('MountPoint'):
        print('  already mounted at', info['MountPoint'])
        return
    mp = Path(tempfile.mkdtemp(prefix=f'ro_{dev}.', dir='/private/tmp'))
    try:
        sp.run([DU, 'mount', 'readOnly', '-mountPoint', str(mp), dev], check=True)
        efi = mp / 'EFI'
        if not efi.is_dir():
            print('  NO EFI dir')
            return
        print('  EFI subdirs:', sorted(p.name for p in efi.iterdir()))
        for rel in ['EFI/BOOT/BOOTx64.efi', 'EFI/OC/OpenCore.efi', 'EFI/OC/config.plist']:
            p = mp / rel
            if p.is_file():
                print(f'  {rel}: size={p.stat().st_size} sha256={sha(p)}')
        cfg = mp / 'EFI/OC/config.plist'
        if cfg.is_file():
            d = plistlib.loads(cfg.read_bytes())
            ba = d.get('NVRAM', {}).get('Add', {}).get('7C436110-AB2A-4BBB-A880-FE41995C9F82', {}).get('boot-args', '')
            print(f'  boot-args: {ba}')
            print(f'  Misc.Boot: ShowPicker={d.get("Misc", {}).get("Boot", {}).get("ShowPicker")} Timeout={d.get("Misc", {}).get("Boot", {}).get("Timeout")} LauncherOption={d.get("Misc", {}).get("Boot", {}).get("LauncherOption")}')
            ng = [k for k in d.get('Kernel', {}).get('Add', []) if 'NootedGreen' in k.get('BundlePath', '') or 'WhateverGreen' in k.get('BundlePath', '')]
            for k in ng:
                print(f'  Kext: {k.get("BundlePath")} Enabled={k.get("Enabled")}')
    finally:
        for _ in range(5):
            st = plistlib.loads(sp.check_output([DU, 'info', '-plist', dev]))
            if st.get('MountPoint') != str(mp):
                break
            if sp.run([DU, 'unmount', dev]).returncode == 0:
                break
            time.sleep(1)
        if mp.exists():
            mp.rmdir()


def main():
    assert os.geteuid() == 0, 'root required'
    listing = plistlib.loads(sp.check_output([DU, 'list', '-plist']))
    for disk in listing['AllDisksAndPartitions']:
        for part in disk.get('Partitions', []):
            if part.get('Content') == 'EFI':
                dev = part['DeviceIdentifier']
                info = plistlib.loads(sp.check_output([DU, 'info', '-plist', dev]))
                if info.get('Internal') is True:
                    inspect_part(dev)


if __name__ == '__main__':
    main()
