"""Move the existing F1-F5 mapping to a system startup service."""

from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time

ROOT = Path(__file__).resolve().parent
USER_AGENT = Path('/Users/a123456/Library/LaunchAgents/local.asus.f1-mute.plist')
HELPER = Path('/Library/PrivilegedHelperTools/local.asus.f1-mute')
DAEMON = Path('/Library/LaunchDaemons/local.asus.f1-mute.plist')
SERVICE = 'system/local.asus.f1-mute'


def put(source, target, mode):
    with TemporaryDirectory(prefix='.asus-hotkeys-', dir=target.parent) as tmp:
        staged = Path(tmp) / target.name
        with staged.open('xb') as stream:
            stream.write(source.read_bytes())
            stream.flush()
            os.fsync(stream.fileno())
        os.chown(staged, 0, 0)
        staged.chmod(mode)
        staged.replace(target)
    assert target.read_bytes() == source.read_bytes()


def main():
    assert os.geteuid() == 0
    assert not HELPER.exists() and not DAEMON.exists()
    assert USER_AGENT.read_bytes() == (ROOT / 'original-user-agent.plist').read_bytes()
    assert sha256((ROOT / 'system-hotkeys').read_bytes()).hexdigest() == '2fbdd742e39c1eefb18a06b195078795dfddd10c7827f2fca86bb59a2ba80c24'
    subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(ROOT / 'system-hotkeys')], check=True)
    subprocess.run(['/usr/bin/plutil', '-lint', str(ROOT / 'local.asus.f1-mute.plist')], check=True)
    backup = ROOT / f'backup-{datetime.now():%Y%m%d-%H%M%S}'
    backup.mkdir()
    shutil.copy2(USER_AGENT, backup / USER_AGENT.name)
    os.chown(backup, 501, 20)
    os.chown(backup / USER_AGENT.name, 501, 20)
    try:
        put(ROOT / 'system-hotkeys', HELPER, 0o755)
        put(ROOT / 'local.asus.f1-mute.plist', DAEMON, 0o644)
        subprocess.run(['/bin/launchctl', 'bootstrap', 'system', str(DAEMON)], check=True)
        for _ in range(30):
            check = subprocess.run([str(HELPER), '--check'], capture_output=True, text=True)
            if check.returncode == 0:
                break
            time.sleep(0.1)
        assert check.returncode == 0, check.stdout + check.stderr
        status = subprocess.check_output(['/bin/launchctl', 'print', SERVICE], text=True)
        assert 'state = running' in status and str(HELPER) in status
        subprocess.run(['/bin/launchctl', 'bootout', 'gui/501/local.asus.f1-mute'],
                       capture_output=True, check=False)
        USER_AGENT.unlink()
        assert DAEMON.read_bytes() == (ROOT / 'local.asus.f1-mute.plist').read_bytes()
    except BaseException:
        subprocess.run(['/bin/launchctl', 'bootout', SERVICE], capture_output=True, check=False)
        DAEMON.unlink(missing_ok=True)
        HELPER.unlink(missing_ok=True)
        if not USER_AGENT.exists():
            shutil.copy2(backup / USER_AGENT.name, USER_AGENT)
            os.chown(USER_AGENT, 501, 20)
        subprocess.run(['/bin/launchctl', 'bootstrap', 'gui/501', str(USER_AGENT)],
                       capture_output=True, check=False)
        raise
    receipt = {
        'backup': str(backup / USER_AGENT.name),
        'helper': str(HELPER),
        'helper_sha256': sha256(HELPER.read_bytes()).hexdigest(),
        'launch_daemon': str(DAEMON),
        'retired_user_agent': str(USER_AGENT),
        'live_mapping_check': check.stdout.strip(),
        'keys': {'F1': 'mute', 'F2': 'volume down', 'F3': 'volume up',
                 'F4': 'display brightness down', 'F5': 'display brightness up'},
        'login_screen_test': 'pending user restart or logout',
    }
    target = ROOT / 'deployment.json'
    target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
    os.chown(target, 501, 20)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
