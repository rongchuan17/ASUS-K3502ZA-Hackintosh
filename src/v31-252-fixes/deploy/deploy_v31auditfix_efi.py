#!/usr/bin/env python3
"""Install NootedGreenK3502ZAV31AuditFix.kext on the pinned internal NVMe EFI (by GPT/Volume UUID)
or rollback to NootedGreenK3502ZAV30AuditFix.kext.

Safety guards:
  - Strictly pins DiskUUID=9C84351A-3C37-40DE-897C-8AA97861A58B
  - Strictly pins VolumeUUID=2B12A68D-CDC7-3F44-905E-9C9791693824
  - Explicitly forbids external USB UUID=44850DE5-5A93-43B2-AAC9-C455AF6047E4
  - Retains all previous kexts (V26Clean..V30AuditFix) and config.before-*.plist backups
  - Read-only remount verification + guaranteed unmount

Usage:
  python3 deploy_v31auditfix_efi.py simulate
  sudo python3 deploy_v31auditfix_efi.py install
  sudo python3 deploy_v31auditfix_efi.py rollback
"""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import plistlib
import shutil
import subprocess as sp
import sys
import tempfile
import time
import uuid

HERE = Path(__file__).resolve().parent
D252 = HERE.parent
WS = D252.parent
STAGE = D252 / 'stage'
CAND_KEXT = D252 / 'kernel/candidate-build-v1/NootedGreenK3502ZAV31AuditFix.kext'

V26 = 'NootedGreenK3502ZAV26Clean.kext'
CCS1 = 'NootedGreenK3502ZAV26CCS1.kext'
CCS2 = 'NootedGreenK3502ZAV26CCS2.kext'
CCS5 = 'NootedGreenK3502ZAV26CCS5.kext'
CCS6 = 'NootedGreenK3502ZAV26CCS6.kext'
PERF1 = 'NootedGreenK3502ZAV27Perf1.kext'
ORPH = 'NootedGreenK3502ZAV28OrphanCap.kext'
GVA = 'NootedGreenK3502ZAV29GvaFix.kext'
PREV = 'NootedGreenK3502ZAV30AuditFix.kext'
NEWK = 'NootedGreenK3502ZAV31AuditFix.kext'
BACK = 'config.before-v31auditfix-20261221.plist'
DU = '/usr/sbin/diskutil'

PINNED_DISK_UUID = '9C84351A-3C37-40DE-897C-8AA97861A58B'
PINNED_VOL_UUID = '2B12A68D-CDC7-3F44-905E-9C9791693824'
FORBIDDEN_USB_UUID = '44850DE5-5A93-43B2-AAC9-C455AF6047E4'

V25 = '2e1b7c0d0153757695bcf6b3c2440f93c4fc5e57554b20c8bf7c8bdcf019e3a9'
BASE_V26 = '29a8ee31e75e41893200ae57008ed7f058c17c82da07edd5a09f9d44bfe4be02'
BASE_CCS1 = 'cd24a0db5b098a0582696c90025a06916bf5018cab574bc4c255e0f49307104c'
BASE_CCS2 = 'dc9b71abcfcf929a06806a81a6c35823c2434531ea9515c10c1242b9cff70345'
BASE_CCS5 = '893bd9f518b8d6854b37107d6b2fb2c58cdbfa6b2723e480d0862f86f88b120c'
BASE_CCS6 = 'a55a4547afd20e61e891d3e46ea168547479b5a8f4156af6d82276db76fea3a9'
BASE_PERF1 = '9c3846a66f890672e6606c4c3c39a8eb4ae95ed46a6284b60274f7ff2046124c'
BASE_ORPH = '04a41b0b15e30d2791dc507d6e8dfb792313714bb3a92f86e3bf6ce6eb871ea3'
BASE_GVA = '071d6cb1ca0c022d69a71d11a0dcb4d96fe1fd2a873aed4d48eadd4bc8e1f789'
OLD = 'a4b8b88a7e9bb892897f9c7638756f43a993eca0ace7d68418fbacb4c1dd707b'
NEW = 'cc256bef9ed83f020c2221959f46ced5b966fcdf9a80b10db053d0f5f1c1d5db'

BIN = 'Contents/MacOS/NootedGreen'
BINS = {
    V26: '81bf75a32f2f69e886355bf868c3784207341b68f0ec084e25185d4c9732131f',
    CCS1: 'ef23ae9daf05e3896be4639b7a8ea426589f02574973274afdd87dc335040139',
    CCS2: '883d9291bf45283f535b30db9c98e05df86c3c68a25349c0abaa4201b67838ad',
    CCS5: '3fc54da5c53ed1bd4e329a9bf45653348c72400ddcce2d1409b4c9d5209198d6',
    CCS6: '883f7177b4b10da34f3954cb3a648f32cf326cf2745bcff10c3547b4822b9cf2',
    PERF1: '26b4aa96ca6115c23f4cbaf3db2a45f5aea6663e82a102cb94682bf0d6f378fe',
    ORPH: 'd0c8ffbdcd66b7d13208a2c05212043cb357c36745f185a563d44fa06453741b',
    GVA: '8bf9cb344e79d60ef0914ca64871a880926217d8b51cc4e3122b8fc63ff60ee4',
    PREV: 'e7422ca644432c2f8350c0594b898a7b4edfbce7c808c05a05a01a4eddd9dfb7',
    NEWK: 'ed8e399de9fcd08ecf47a1cce3e3d92ab8d2cf123e946936a044aadb0300643d',
}


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def copy_tree_clean(src: Path, dst: Path):
    dst.mkdir(parents=True, exist_ok=True)
    for root, _, files in os.walk(src):
        rel = Path(root).relative_to(src)
        cur = dst / rel
        cur.mkdir(parents=True, exist_ok=True)
        for fn in files:
            sf = Path(root) / fn
            df = cur / fn
            shutil.copyfile(sf, df)
            df.chmod(sf.stat().st_mode & 0o777)


def verify_codesign_ascii(path: Path):
    s = str(path.resolve())
    if s.isascii():
        sp.run(['/usr/bin/codesign', '--verify', '--strict', '--deep', s], check=True)
        return
    with tempfile.TemporaryDirectory(prefix='kext_cs_', dir='/private/tmp') as td:
        t = Path(td) / path.name
        copy_tree_clean(path, t)
        sp.run(['/usr/bin/codesign', '--verify', '--strict', '--deep', str(t)], check=True)


def bundle(path, name):
    path = Path(path).resolve()
    expected = {
        'Contents/Info.plist': '58e1dcc90e34756f183f95e76a34d83574b0b5355fa560c2f23e87b43129e6f2',
        BIN: BINS[name],
        'Contents/_CodeSignature/CodeResources': '6686de10a28a2fe11b36cbb86dcbacc827cfc4ea116b4dabf1845e5aee629e9b',
    }
    require(path.is_dir() and not path.is_symlink(), str(path))
    files = {}
    for f in path.rglob('*'):
        require(not f.is_symlink(), 'link in bundle')
        if not f.is_dir():
            key = str(f.relative_to(path))
            require(key in expected and f.is_file(), 'unexpected file ' + key)
            files[key] = f.read_bytes()
    require({k: sha(v) for k, v in files.items()} == expected, 'bundle mismatch ' + str(path))
    verify_codesign_ascii(path)
    return files


def configs():
    old = (STAGE / BACK).read_bytes()
    new = (STAGE / 'config.v31auditfix.plist').read_bytes()
    require(sha(old) == OLD and sha(new) == NEW, 'config hash mismatch')
    require(old.count(PREV.encode()) == 1 and old.replace(PREV.encode(), NEWK.encode()) == new, 'config byte diff')
    d = plistlib.loads(old)
    add = d['Kernel']['Add'][30]
    require(add['Enabled'] is True and add['BundlePath'] == PREV, 'entry mismatch')
    add['BundlePath'] = NEWK
    require(d == plistlib.loads(new), 'unexpected plist changes')
    return old, new


def locate_internal_efi():
    listing = plistlib.loads(sp.check_output([DU, 'list', '-plist']))
    matches = []
    for disk in listing['AllDisksAndPartitions']:
        for part in disk.get('Partitions', []):
            if part.get('Content') != 'EFI':
                continue
            dev = part['DeviceIdentifier']
            d = plistlib.loads(sp.check_output([DU, 'info', '-plist', dev]))
            duid = d.get('DiskUUID', '').upper()
            vuid = d.get('VolumeUUID', '').upper()
            require(not (duid == FORBIDDEN_USB_UUID and duid == PINNED_DISK_UUID), 'USB UUID conflict')
            if d.get('Internal') is True and duid == PINNED_DISK_UUID and vuid == PINNED_VOL_UUID:
                matches.append((dev, d))
    require(len(matches) == 1, f'expected exactly 1 pinned internal EFI, found {len(matches)}')
    return matches[0][0]


def info(disk):
    d = plistlib.loads(sp.check_output([DU, 'info', '-plist', disk]))
    require(
        d['DeviceIdentifier'] == disk
        and d['Internal'] is True
        and d['Content'] == 'EFI'
        and d['DiskUUID'].upper() == PINNED_DISK_UUID
        and d['VolumeUUID'].upper() == PINNED_VOL_UUID
        and d['DiskUUID'].upper() != FORBIDDEN_USB_UUID,
        'wrong EFI',
    )
    return d


@contextmanager
def mounted(disk, ro):
    require(not info(disk).get('MountPoint'), f'{disk} already mounted')
    mp = Path(tempfile.mkdtemp(prefix='v31afefi.', dir='/private/tmp'))
    try:
        sp.run([DU, 'mount'] + (['readOnly'] if ro else []) + ['-mountPoint', str(mp), disk], check=True)
        require(info(disk).get('MountPoint') == str(mp) and mp.is_mount(), 'wrong mount point')
        require(bool(os.statvfs(mp).f_flag & os.ST_RDONLY) == ro, 'mount mode mismatch')
        print(disk, 'internal EFI UUIDs verified', 'read-only' if ro else 'read-write', flush=True)
        yield mp / 'EFI/OC'
    finally:
        for _ in range(5):
            if info(disk).get('MountPoint') != str(mp):
                break
            if sp.run([DU, 'unmount', disk]).returncode == 0:
                break
            time.sleep(2)
        require(not info(disk).get('MountPoint') and not mp.is_mount(), 'unmount failed')
        if mp.exists():
            mp.rmdir()


def put(path, data):
    with path.open('xb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    require(path.read_bytes() == data, 'readback failed ' + str(path))


def switch(oc, before, after):
    tmp = oc / ('v31af-' + uuid.uuid4().hex + '.tmp')
    put(tmp, after)
    require((oc / 'config.plist').read_bytes() == before, 'config drift')
    os.replace(tmp, oc / 'config.plist')
    os.sync()
    require((oc / 'config.plist').read_bytes() == after, 'config readback mismatch')


def verify(oc, cfg, old, ready):
    current = (oc / 'config.plist').read_bytes()
    require(current == cfg, 'unexpected live config ' + sha(current))
    require(sha((oc / 'config.before-v26-20261217.plist').read_bytes()) == V25, 'v25 backup mismatch')
    bundle(oc / 'Kexts' / V26, V26)
    require(sha((oc / 'config.before-ccs1-20261217.plist').read_bytes()) == BASE_V26, 'base v26 backup mismatch')
    bundle(oc / 'Kexts' / CCS1, CCS1)
    require(sha((oc / 'config.before-ccs2-20261217.plist').read_bytes()) == BASE_CCS1, 'CCS1 backup mismatch')
    bundle(oc / 'Kexts' / CCS2, CCS2)
    require(sha((oc / 'config.before-ccs5-20261218.plist').read_bytes()) == BASE_CCS2, 'CCS2 backup mismatch')
    bundle(oc / 'Kexts' / CCS5, CCS5)
    require(sha((oc / 'config.before-ccs6-20261218.plist').read_bytes()) == BASE_CCS5, 'CCS5 backup mismatch')
    bundle(oc / 'Kexts' / CCS6, CCS6)
    require(sha((oc / 'config.before-perf1-20261218.plist').read_bytes()) == BASE_CCS6, 'CCS6 backup mismatch')
    bundle(oc / 'Kexts' / PERF1, PERF1)
    require(sha((oc / 'config.before-orphancap-20261220.plist').read_bytes()) == BASE_PERF1, 'Perf1 backup mismatch')
    bundle(oc / 'Kexts' / ORPH, ORPH)
    require(sha((oc / 'config.before-gvafix-20261220.plist').read_bytes()) == BASE_ORPH, 'OrphanCap backup mismatch')
    bundle(oc / 'Kexts' / GVA, GVA)
    require(sha((oc / 'config.before-v30auditfix-20261220.plist').read_bytes()) == BASE_GVA, 'V30AuditFix backup mismatch')
    bundle(oc / 'Kexts' / PREV, PREV)
    if ready or (oc / BACK).exists():
        require((oc / BACK).read_bytes() == old, 'V30AuditFix backup mismatch')
    if ready or (cfg == old and (oc / 'Kexts' / NEWK).exists() and not (oc / BACK).exists()):
        bundle(oc / 'Kexts' / NEWK, NEWK)
    print(
        'verified config', sha(current),
        'v26..V30AuditFix OK',
        'V31AuditFix OK' if ready else '',
        flush=True,
    )


def apply(oc, old, new, files):
    cfg = oc / 'config.plist'
    if files is None:
        require(cfg.read_bytes() == new and (oc / BACK).read_bytes() == old, 'rollback source mismatch')
        bundle(oc / 'Kexts' / PREV, PREV)
        switch(oc, new, old)
        verify(oc, old, old, False)
        return
    verify(oc, old, old, False)
    dest = oc / 'Kexts' / NEWK
    require(shutil.disk_usage(oc).free > 10000000, 'insufficient EFI space')
    if not dest.exists():
        tmp = dest.parent / ('v31af-' + uuid.uuid4().hex + '.kext')
        tmp.mkdir()
        for key, data in files.items():
            path = tmp / key
            path.parent.mkdir(parents=True, exist_ok=True)
            put(path, data)
        bundle(tmp, NEWK)
        require(not dest.exists(), 'destination appeared')
        tmp.rename(dest)
    bundle(dest, NEWK)
    if not (oc / BACK).exists():
        put(oc / BACK, old)
    os.sync()
    verify(oc, old, old, True)
    try:
        switch(oc, old, new)
        verify(oc, new, old, True)
    except BaseException:
        if cfg.read_bytes() == new:
            switch(oc, new, old)
        raise


def main(mode):
    old, new = configs()
    files = None if mode == 'rollback' else bundle(CAND_KEXT, NEWK)
    print(time.strftime('%Y-%m-%d %H:%M:%S %Z'), mode, 'local verification OK', flush=True)
    if mode == 'simulate':
        with tempfile.TemporaryDirectory() as td:
            oc = Path(td) / 'EFI/OC'
            (oc / 'Kexts').mkdir(parents=True)
            copy_tree_clean(next(WS.glob('229-*/stage2-kernel/candidate-build')) / V26, oc / 'Kexts' / V26)
            copy_tree_clean(next(WS.glob('230-*/candidate-build')) / CCS1, oc / 'Kexts' / CCS1)
            copy_tree_clean(next(WS.glob('231-*/candidate-build')) / CCS2, oc / 'Kexts' / CCS2)
            copy_tree_clean(next(WS.glob('236-*/candidate-build')) / CCS5, oc / 'Kexts' / CCS5)
            copy_tree_clean(next(WS.glob('237-*/candidate-build')) / CCS6, oc / 'Kexts' / CCS6)
            copy_tree_clean(next(WS.glob('241-*/candidate-build')) / PERF1, oc / 'Kexts' / PERF1)
            copy_tree_clean(next(WS.glob('245-*/candidate-build')) / ORPH, oc / 'Kexts' / ORPH)
            copy_tree_clean(next(WS.glob('246-*/kernel/candidate-build')) / GVA, oc / 'Kexts' / GVA)
            copy_tree_clean(next(WS.glob('250-*/kernel/candidate-build-final')) / PREV, oc / 'Kexts' / PREV)
            put(oc / 'config.before-v26-20261217.plist', next(WS.glob('221-*/部署/v25.plist')).read_bytes())
            put(oc / 'config.before-ccs1-20261217.plist', next(WS.glob('230-*/deploy/config.before-ccs1-20261217.plist')).read_bytes())
            put(oc / 'config.before-ccs2-20261217.plist', next(WS.glob('231-*/deploy/config.before-ccs2-20261217.plist')).read_bytes())
            put(oc / 'config.before-ccs5-20261218.plist', next(WS.glob('236-*/deploy/config.before-ccs5-20261218.plist')).read_bytes())
            put(oc / 'config.before-ccs6-20261218.plist', next(WS.glob('237-*/deploy/config.before-ccs6-20261218.plist')).read_bytes())
            put(oc / 'config.before-perf1-20261218.plist', next(WS.glob('241-*/deploy/config.before-perf1-20261218.plist')).read_bytes())
            put(oc / 'config.before-orphancap-20261220.plist', next(WS.glob('245-*/deploy/config.before-orphancap-20261220.plist')).read_bytes())
            put(oc / 'config.before-gvafix-20261220.plist', next(WS.glob('246-*/kernel/deploy/config.before-gvafix-20261220.plist')).read_bytes())
            put(oc / 'config.before-v30auditfix-20261220.plist', next(WS.glob('251-*/stage/config.before-v30auditfix-20261220.plist')).read_bytes())
            put(oc / 'config.plist', old)
            apply(oc, old, new, files)
            apply(oc, old, new, None)
            verify(oc, old, old, True)
            print('SIMULATION PASS (V30AuditFix <-> V31AuditFix install + rollback verified in temp dir; internal EFI untouched)')
        return
    require(os.geteuid() == 0, 'administrator required')
    disk = locate_internal_efi()
    install = mode == 'install'
    with mounted(disk, True) as oc:
        if install:
            verify(oc, old, old, False)
        else:
            require((oc / 'config.plist').read_bytes() == new and (oc / BACK).read_bytes() == old, 'rollback mismatch')
            bundle(oc / 'Kexts' / PREV, PREV)
        print('free bytes', shutil.disk_usage(oc).free, flush=True)
    with mounted(disk, False) as oc:
        apply(oc, old, new, files)
    with mounted(disk, True) as oc:
        verify(oc, new if install else old, old, install)
        require((oc / BACK).read_bytes() == old, 'backup readback')
        print('READ-ONLY REMOUNT PASS', BINS[NEWK if install else PREV], flush=True)
    require(not info(disk).get('MountPoint'), 'still mounted')
    print(disk, mode, 'PASS, unmounted. Manual reboot pending.')


if __name__ == '__main__':
    require(len(sys.argv) == 2 and sys.argv[1] in ('simulate', 'install', 'rollback'), 'simulate | install | rollback')
    main(sys.argv[1])
