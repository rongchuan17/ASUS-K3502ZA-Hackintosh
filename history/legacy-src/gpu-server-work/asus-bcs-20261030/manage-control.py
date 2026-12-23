#!/usr/bin/python3
"""单变量配置对照的安装/回退；完整校验EFI及已有驱动。"""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
EFI = Path('/Volumes/OC/EFI')
CONFIG = EFI / 'OC/config.plist'
HOME = Path('/Library/Application Support/ASUSBCSOnce')
DAEMON = Path('/Library/LaunchDaemons/local.asus.bcs-once.plist')
STATE = HERE / 'installation.json'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def manifest(root):
    return {str(f.relative_to(root)): sha(f.read_bytes()) for f in root.rglob('*') if f.is_file()}

def main():
    assert os.geteuid() == 0, '需要通过系统窗口授权。'
    assert not (HERE / 'INSTALLATION_CANCELLED').exists(), '用户已取消安装，仅允许导出EFI。'
    restore = sys.argv[1:] == ['--restore']
    assert restore or sys.argv[1:] == ['--install']
    plan = json.loads((HERE / 'plan.json').read_text())
    disk = plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil', 'info', '-plist', '/Volumes/OC']))
    assert disk['DiskUUID'] == plan['partition_uuid'] and disk['WritableVolume'], 'EFI身份或写入状态不符。'
    before = manifest(EFI)
    protected = lambda m: {k:v for k,v in m.items() if k != 'OC/config.plist'}
    assert protected(before) == protected(plan['efi_before']), '其他EFI文件已变化。'
    assert manifest(HERE / 'backup-usb/EFI') == plan['efi_before'], '备份校验失败。'
    for root, expected in plan['protected'].items():
        assert manifest(Path(root)) == expected, '现有驱动已变化：' + root
    expected = plan['config_after_sha'] if restore else plan['config_before_sha']
    assert sha(CONFIG.read_bytes()) == expected, '当前配置与预期不符。'
    if restore:
        assert json.loads(STATE.read_text())['state'] == 'installed-awaiting-user-reboot'
        data = (HERE / 'backup-usb/EFI/OC/config.plist').read_bytes()
    else:
        assert not STATE.exists() and not HOME.exists() and not DAEMON.exists(), '已有操作记录或采集任务。'
        data = (HERE / 'config-candidate.plist').read_bytes()
        assert sha(data) == plan['config_after_sha']
        source = HERE / 'collect-next-boot.py'
        assert sha(source.read_bytes()) == plan['collector_sha']
    original = CONFIG.read_bytes()
    temporary = CONFIG.with_name('.asus-bcs-config.tmp')
    assert not temporary.exists()
    try:
        if not restore:
            HOME.mkdir(mode=0o755)
            script = HOME / 'collector.py'
            shutil.copyfile(source, script)
            script.chmod(0o755)
            os.chown(script, 0, 0)
            daemon = {'Label':'local.asus.bcs-once', 'ProgramArguments':['/usr/bin/python3', str(script)],
                      'RunAtLoad':True, 'ProcessType':'Background', 'UserName':'root', 'GroupName':'staff'}
            DAEMON.write_bytes(plistlib.dumps(daemon))
            os.chown(DAEMON, 0, 0)
            DAEMON.chmod(0o644)
        temporary.write_bytes(data)
        assert sha(temporary.read_bytes()) == sha(data)
        os.replace(temporary, CONFIG)
        after = manifest(EFI)
        assert protected(after) == protected(before)
        assert after['OC/config.plist'] == sha(data)
        for root, expected in plan['protected'].items():
            assert manifest(Path(root)) == expected
        if restore:
            DAEMON.unlink(missing_ok=True)
        record = {'state':'restored-awaiting-user-reboot' if restore else 'installed-awaiting-user-reboot',
                  'time':time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'variable':plan['variable'],
                  'only_config_changed':True, 'drivers_preserved':True,
                  'reboot_requested':False, 'sleep_requested':False,
                  'collector':'removed' if restore else 'scheduled-for-next-boot-only'}
        STATE.write_text(json.dumps(record, indent=2, ensure_ascii=False))
        owner = HERE.stat()
        os.chown(STATE, owner.st_uid, owner.st_gid)
        subprocess.run(['/bin/sync'], check=True)
        print(json.dumps(record, ensure_ascii=False))
    except BaseException:
        if CONFIG.read_bytes() != original:
            temporary.write_bytes(original)
            os.replace(temporary, CONFIG)
        temporary.unlink(missing_ok=True)
        if not restore:
            DAEMON.unlink(missing_ok=True)
            if HOME.exists():
                shutil.rmtree(HOME)
        raise

if __name__ == '__main__':
    main()
