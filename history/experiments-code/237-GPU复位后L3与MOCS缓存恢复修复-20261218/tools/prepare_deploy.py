"""Prepare offline CCS6 OpenCore config diff & deploy script (never touches disk0s10)."""
from pathlib import Path
import hashlib, json, plistlib, re, subprocess

ROOT = Path(__file__).resolve().parent.parent
WS = ROOT.parent
OLD_DEPLOY = next(WS.glob('236-*/deploy'))
DEPLOY = ROOT / 'deploy'
DEPLOY.mkdir(exist_ok=True)

cfg = (OLD_DEPLOY / 'config.ccs5.plist').read_bytes()
sha = lambda data: hashlib.sha256(data).hexdigest()
assert sha(cfg) == '893bd9f518b8d6854b37107d6b2fb2c58cdbfa6b2723e480d0862f86f88b120c'
new = cfg.replace(b'NootedGreenK3502ZAV26CCS5.kext', b'NootedGreenK3502ZAV26CCS6.kext')
assert len(new) == len(cfg) and sum(a != b for a, b in zip(cfg, new)) == 1

old_p = plistlib.loads(cfg)
new_p = plistlib.loads(new)
assert old_p['Kernel']['Add'][30]['BundlePath'] == 'NootedGreenK3502ZAV26CCS5.kext'
assert new_p['Kernel']['Add'][30]['BundlePath'] == 'NootedGreenK3502ZAV26CCS6.kext'
assert old_p['NVRAM'] == new_p['NVRAM']

oc = WS / '04-原始工程快照/02-ChatGPT服务器工程/work/asus-sleep-audit-20261030/capture-channel-audit/reference/oc-1.0.7/Utilities/ocvalidate/ocvalidate'
out = []
for name, blob in [('config.before-ccs6-20261218.plist', cfg), ('config.ccs6.plist', new)]:
    p = DEPLOY / name
    p.write_bytes(blob)
    print(name, sha(blob))
    subprocess.run(['/usr/bin/plutil', '-lint', str(p)], check=True)
    r = subprocess.run([str(oc), str(p)], capture_output=True, text=True)
    s = r.stdout + r.stderr
    p.with_suffix('.oclog').write_text(s)
    out.append((r.returncode, re.sub(r'validating .*? in \d+ ms\.', 'validating CFG in X ms.', s)))
assert out[0] == out[1] and out[0][0] == 1 and out[0][1].count('No schema for HideVerbose') == 4
print('PASS ocvalidate identical (only the 4 pre-existing HideVerbose schema notices, zero new issues)')

ccs6_meta = json.loads((ROOT / 'candidate-build/result.json').read_text())
ccs6_sha = ccs6_meta['sha256']
new_cfg_sha = sha(new)

deploy_script = f'''"""Install CCS6 on the pinned internal EFI or restore its CCS5 configuration.
NEVER run 'install' without explicit user approval. Use 'simulate' for offline verification."""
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
V26 = 'NootedGreenK3502ZAV26Clean.kext'
CCS1 = 'NootedGreenK3502ZAV26CCS1.kext'
CCS2 = 'NootedGreenK3502ZAV26CCS2.kext'
PREV = 'NootedGreenK3502ZAV26CCS5.kext'
CCS = 'NootedGreenK3502ZAV26CCS6.kext'
BACK = 'config.before-ccs6-20261218.plist'
DISK = 'disk0s10'
DU = '/usr/sbin/diskutil'
V25 = '2e1b7c0d0153757695bcf6b3c2440f93c4fc5e57554b20c8bf7c8bdcf019e3a9'
BASE_V26 = '29a8ee31e75e41893200ae57008ed7f058c17c82da07edd5a09f9d44bfe4be02'
BASE_CCS1 = 'cd24a0db5b098a0582696c90025a06916bf5018cab574bc4c255e0f49307104c'
BASE_CCS2 = 'dc9b71abcfcf929a06806a81a6c35823c2434531ea9515c10c1242b9cff70345'
OLD = '893bd9f518b8d6854b37107d6b2fb2c58cdbfa6b2723e480d0862f86f88b120c'
NEW = '{new_cfg_sha}'
BIN = 'Contents/MacOS/NootedGreen'
BINS = {{
    V26: '81bf75a32f2f69e886355bf868c3784207341b68f0ec084e25185d4c9732131f',
    CCS1: 'ef23ae9daf05e3896be4639b7a8ea426589f02574973274afdd87dc335040139',
    CCS2: '883d9291bf45283f535b30db9c98e05df86c3c68a25349c0abaa4201b67838ad',
    PREV: '3fc54da5c53ed1bd4e329a9bf45653348c72400ddcce2d1409b4c9d5209198d6',
    CCS: '{ccs6_sha}',
}}


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def bundle(path, name):
    expected = {{
        'Contents/Info.plist': '58e1dcc90e34756f183f95e76a34d83574b0b5355fa560c2f23e87b43129e6f2',
        BIN: BINS[name],
        'Contents/_CodeSignature/CodeResources': '6686de10a28a2fe11b36cbb86dcbacc827cfc4ea116b4dabf1845e5aee629e9b',
    }}
    require(path.is_dir() and not path.is_symlink(), str(path))
    files = {{}}
    for f in path.rglob('*'):
        require(not f.is_symlink(), 'link in bundle')
        if not f.is_dir():
            key = str(f.relative_to(path))
            require(key in expected and f.is_file(), 'unexpected file ' + key)
            files[key] = f.read_bytes()
    require({{k: sha(v) for k, v in files.items()}} == expected, 'bundle mismatch ' + str(path))
    sp.run(['/usr/bin/codesign', '--verify', '--strict', '--deep', str(path)], check=True)
    return files


def configs():
    old = (HERE / BACK).read_bytes()
    new = (HERE / 'config.ccs6.plist').read_bytes()
    require(sha(old) == OLD and sha(new) == NEW, 'config hash mismatch')
    require(old.count(PREV.encode()) == 1 and old.replace(PREV.encode(), CCS.encode()) == new, 'config byte diff')
    d = plistlib.loads(old)
    add = d['Kernel']['Add'][30]
    require(add['Enabled'] is True and add['BundlePath'] == PREV, 'entry mismatch')
    add['BundlePath'] = CCS
    require(d == plistlib.loads(new), 'unexpected plist changes')
    return old, new


def info():
    d = plistlib.loads(sp.check_output([DU, 'info', '-plist', DISK]))
    require(
        d['DeviceIdentifier'] == DISK and d['Internal'] is True and d['Content'] == 'EFI'
        and d['DiskUUID'].upper() == '9C84351A-3C37-40DE-897C-8AA97861A58B'
        and d['VolumeUUID'].upper() == '2B12A68D-CDC7-3F44-905E-9C9791693824',
        'wrong EFI',
    )
    return d


@contextmanager
def mounted(ro):
    require(not info().get('MountPoint'), 'already mounted')
    mp = Path(tempfile.mkdtemp(prefix='ccs6efi.', dir='/private/tmp'))
    try:
        sp.run([DU, 'mount'] + (['readOnly'] if ro else []) + ['-mountPoint', str(mp), DISK], check=True)
        require(info().get('MountPoint') == str(mp) and mp.is_mount(), 'wrong mount point')
        require(bool(os.statvfs(mp).f_flag & os.ST_RDONLY) == ro, 'mount mode mismatch')
        print(DISK, 'internal EFI UUIDs verified', 'read-only' if ro else 'read-write', flush=True)
        yield mp / 'EFI/OC'
    finally:
        for _ in range(5):
            if info().get('MountPoint') != str(mp):
                break
            if sp.run([DU, 'unmount', DISK]).returncode == 0:
                break
            time.sleep(2)
        require(not info().get('MountPoint') and not mp.is_mount(), 'unmount failed')
        if mp.exists():
            mp.rmdir()


def put(path, data):
    with path.open('xb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    require(path.read_bytes() == data, 'readback failed ' + str(path))


def switch(oc, before, after):
    tmp = oc / ('ccs6-' + uuid.uuid4().hex + '.tmp')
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
    bundle(oc / 'Kexts' / PREV, PREV)
    if ready or (oc / BACK).exists():
        require((oc / BACK).read_bytes() == old, 'CCS5 backup mismatch')
    if ready or (cfg == old and (oc / 'Kexts' / CCS).exists() and not (oc / BACK).exists()):
        bundle(oc / 'Kexts' / CCS, CCS)
    print('verified config', sha(current), 'v26, CCS1, CCS2, and CCS5 OK', 'CCS6 OK' if ready else '', flush=True)


def apply(oc, old, new, files):
    cfg = oc / 'config.plist'
    if files is None:
        require(cfg.read_bytes() == new and (oc / BACK).read_bytes() == old, 'rollback source mismatch')
        bundle(oc / 'Kexts' / PREV, PREV)
        switch(oc, new, old)
        verify(oc, old, old, False)
        return
    verify(oc, old, old, False)
    dest = oc / 'Kexts' / CCS
    require(shutil.disk_usage(oc).free > 10000000, 'insufficient EFI space')
    if not dest.exists():
        tmp = dest.parent / ('ccs6-' + uuid.uuid4().hex + '.kext')
        tmp.mkdir()
        for key, data in files.items():
            path = tmp / key
            path.parent.mkdir(parents=True, exist_ok=True)
            put(path, data)
        bundle(tmp, CCS)
        require(not dest.exists(), 'destination appeared')
        tmp.rename(dest)
    bundle(dest, CCS)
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
    files = None if mode == 'rollback' else bundle(HERE.parent / 'candidate-build' / CCS, CCS)
    print(time.strftime('%Y-%m-%d %H:%M:%S %Z'), mode, 'local verification OK', flush=True)
    if mode == 'simulate':
        ws = HERE.parent.parent
        with tempfile.TemporaryDirectory() as td:
            oc = Path(td) / 'EFI/OC'
            (oc / 'Kexts').mkdir(parents=True)
            shutil.copytree(next(ws.glob('229-*/stage2-kernel/candidate-build')) / V26, oc / 'Kexts' / V26, copy_function=shutil.copyfile)
            shutil.copytree(next(ws.glob('230-*/candidate-build')) / CCS1, oc / 'Kexts' / CCS1, copy_function=shutil.copyfile)
            shutil.copytree(next(ws.glob('231-*/candidate-build')) / CCS2, oc / 'Kexts' / CCS2, copy_function=shutil.copyfile)
            shutil.copytree(next(ws.glob('236-*/candidate-build')) / PREV, oc / 'Kexts' / PREV, copy_function=shutil.copyfile)
            put(oc / 'config.before-v26-20261217.plist', next(ws.glob('221-*/部署/v25.plist')).read_bytes())
            put(oc / 'config.before-ccs1-20261217.plist', next(ws.glob('230-*/deploy/config.before-ccs1-20261217.plist')).read_bytes())
            put(oc / 'config.before-ccs2-20261217.plist', next(ws.glob('231-*/deploy/config.before-ccs2-20261217.plist')).read_bytes())
            put(oc / 'config.before-ccs5-20261218.plist', next(ws.glob('236-*/deploy/config.before-ccs5-20261218.plist')).read_bytes())
            put(oc / 'config.plist', old)
            apply(oc, old, new, files)
            apply(oc, old, new, None)
            verify(oc, old, old, True)
            print('SIMULATION PASS (install + rollback verified in temp dir; disk0s10 untouched)')
        return
    require(os.geteuid() == 0, 'administrator required')
    install = mode == 'install'
    with mounted(True) as oc:
        if install:
            verify(oc, old, old, False)
        else:
            require((oc / 'config.plist').read_bytes() == new and (oc / BACK).read_bytes() == old, 'rollback mismatch')
            bundle(oc / 'Kexts' / PREV, PREV)
        print('free bytes', shutil.disk_usage(oc).free, flush=True)
    with mounted(False) as oc:
        apply(oc, old, new, files)
    with mounted(True) as oc:
        verify(oc, new if install else old, old, install)
        require((oc / BACK).read_bytes() == old, 'backup readback')
        print('READ-ONLY REMOUNT PASS', BINS[CCS if install else PREV], flush=True)
    require(not info().get('MountPoint'), 'still mounted')
    print(DISK, mode, 'PASS, unmounted. Manual reboot pending.')


if __name__ == '__main__':
    require(len(sys.argv) == 2 and sys.argv[1] in ('simulate', 'install', 'rollback'), 'simulate | install | rollback')
    main(sys.argv[1])
'''

(DEPLOY / 'deploy_ccs6.py').write_text(deploy_script)
print('Wrote deploy/deploy_ccs6.py (CCS6 sha256=', ccs6_sha, ')')
