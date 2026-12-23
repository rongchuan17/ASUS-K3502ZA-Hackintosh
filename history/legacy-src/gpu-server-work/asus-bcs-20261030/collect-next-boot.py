#!/usr/bin/python3
"""下次开机的一次性只读采集；不请求睡眠、重启或图形重置。"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

BASELINE_BOOT = '8DB871C5-F44E-40CE-9953-727A88E9916D'
HOME = Path('/Library/Application Support/ASUSBCSOnce')
DONE = HOME / 'completed.json'
PLIST = Path('/Library/LaunchDaemons/local.asus.bcs-once.plist')

def run(argv, timeout=12):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return r.stdout + '\n' + r.stderr
    except Exception as e:
        return repr(e)

def save(path, data):
    path.write_text(data)
    os.chown(path, 0, 20)
    path.chmod(0o640)

def main():
    boot = run(['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid']).strip()
    if boot == BASELINE_BOOT or DONE.exists():
        return
    dest = Path(tempfile.mkdtemp(prefix='ASUS-BCS-', dir='/private/var/tmp'))
    os.chown(dest, 0, 20)
    dest.chmod(0o750)
    start = time.monotonic()
    save(dest / 'system.txt', run(['/usr/sbin/sysctl', 'kern.bootsessionuuid', 'kern.boottime', 'kern.bootargs']))
    save(dest / 'loaded-kexts.txt', run(['/usr/bin/kmutil', 'showloaded', '--list-only']))
    # 前几秒保存启动日志，后续覆盖重置通常出现的约80秒窗口。
    for second in (0, 5, 15, 30, 60, 90, 120, 180):
        time.sleep(max(0, start + second - time.monotonic()))
        save(dest / ('dmesg-%03d.txt' % second), run(['/sbin/dmesg']))
        save(dest / ('accelerator-%03d.txt' % second), run(['/usr/sbin/ioreg', '-r', '-c', 'IntelAccelerator', '-l', '-w0']))
    src = Path('/tmp/xedrv-WindowServer.log')
    if src.is_file():
        save(dest / 'WindowServer-driver.log', src.read_text(errors='replace'))
    cutoff = time.time() - (time.monotonic() - start) - 30
    for p in Path('/Library/Logs/DiagnosticReports').iterdir():
        if p.is_file() and p.stat().st_mtime >= cutoff and (p.suffix in ('.gpuRestart', '.panic') or (p.name.startswith('WindowServer') and p.suffix == '.ips')):
            save(dest / p.name, p.read_text(errors='replace'))
    result = {'boot_uuid': boot, 'output': str(dest), 'elapsed': time.monotonic() - start,
              'read_only': True, 'sleep_requested': False, 'reboot_requested': False}
    save(dest / 'completed.json', json.dumps(result, indent=2))
    DONE.write_text(json.dumps(result, indent=2))
    DONE.chmod(0o644)
    # 完成后撤掉开机任务，不持续驻留。
    PLIST.unlink(missing_ok=True)

if __name__ == '__main__':
    main()
