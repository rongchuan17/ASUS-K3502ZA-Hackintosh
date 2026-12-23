#!/usr/bin/env python3
"""仅测试显示关闭/恢复；不请求系统睡眠，不修改持久电源设置。"""
import argparse, importlib.util, json, os, pathlib, subprocess, sys, time
ROOT = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('asus_sleep_case', ROOT / 'sleep-case.py')
case = importlib.util.module_from_spec(spec)
spec.loader.exec_module(case)

def collect_after(run):
    test = json.loads((run / 'test.json').read_text())
    prior = json.loads((run / 'before/diagnostic-report-inventory.json').read_text())
    out = run / ('after-' + case.stamp())
    case.capture(out, prior)
    case.write(out / 'boot-comparison.json', dict(before=test['boot_uuid'], after=case.boot(), same_boot=test['boot_uuid'] == case.boot()))
    if (run / 'live').exists():
        (run / 'live/stop').write_text('显示测试采集结束\n')
    print('采集已保存：', out, flush=True)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['test', 'after'])
    p.add_argument('--ready', action='store_true')
    p.add_argument('--auto-wake', action='store_true')
    p.add_argument('--user-mode', action='store_true')
    args = p.parse_args()
    if args.action == 'test' and not args.ready:
        p.error('请先保存工作，再使用 test --ready。')
    if args.user_mode:
        original_command = case.command
        def unprivileged(cmd, timeout=45):
            if cmd[:2] == ['sudo', '-n']:
                cmd = cmd[2:]
            return original_command(cmd, timeout)
        case.command = unprivileged
        print('普通权限采集；内核环形日志若读取失败，会保留错误。', flush=True)
    elif subprocess.run(['sudo', '-v']).returncode:
        sys.exit('管理员验证失败，未请求关闭显示。')
    runs = ROOT / 'display-tests'
    runs.mkdir(exist_ok=True)
    if args.action == 'after':
        tests = sorted(runs.glob('*/test.json'))
        if not tests:
            sys.exit('没有已标记的显示测试。')
        collect_after(tests[-1].parent)
        return
    if case.mode() != 'native-framebuffer-power':
        sys.exit('未开始：当前磁盘配置不是已核对的原生显示电源对照。请反馈，不要自行改参数。')
    run = runs / ('display-' + case.stamp())
    run.mkdir()
    print('正在保存测试前状态……', flush=True)
    case.capture(run / 'before')
    before = run / 'before'
    loaded = (before / 'loaded-kexts.txt').read_text(errors='replace')
    patch = (before / 'patch-status.txt').read_text(errors='replace')
    bootargs = (before / 'system.txt').read_text().splitlines()[0].split()[1:]
    expected = json.loads((ROOT / 'build-identity.json').read_text())['uuid']
    if expected not in loaded or '-ngreenfbdpms' not in bootargs or '"asus-sleepdiag-nvramfix-state" = "applied"' not in patch:
        sys.exit('未开始：实际驱动、启动参数或绕过应用状态不匹配。')
    case.decode(patch)
    # 断言有硬性时限，即使终端退出，也不会永久阻止自动睡眠。
    inhibitor = subprocess.Popen(['/usr/bin/caffeinate', '-i', '-t', '180'])
    live = run / 'live'
    live.mkdir()
    monitor = None
    try:
        time.sleep(1)
        rc, assertions = case.command(['/usr/bin/pmset', '-g', 'assertions'])
        (run / 'display-test-assertion.txt').write_bytes(assertions)
        txt = assertions.decode(errors='replace')
        owned = [line for line in txt.splitlines() if ('pid ' + str(inhibitor.pid) + '(caffeinate)') in line]
        if rc or inhibitor.poll() is not None or not any('PreventUserIdleSystemSleep' in line for line in owned):
            sys.exit('未开始：未确认临时阻止自动睡眠的状态。')
        with (live / 'collector-output.txt').open('wb') as output:
            monitor_cmd = [sys.executable, str(ROOT / 's2-live.py'), str(live), '--seconds', '180']
            if not args.user_mode:
                monitor_cmd = ['sudo', '-n'] + monitor_cmd
            monitor = subprocess.Popen(monitor_cmd, stdout=output, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + 8
        while not (live / 'ready.json').exists() and monitor.poll() is None and time.monotonic() < deadline:
            time.sleep(0.1)
        if not (live / 'ready.json').exists():
            sys.exit('未开始：实时采集未就绪。')
        case.write(run / 'test.json', dict(time=case.now(), boot_uuid=case.boot(), mode=case.mode(), event='display-off-only', observation='pending', inhibitor_pid=inhibitor.pid, inhibitor_limit_seconds=180, auto_wake=args.auto_wake, user_mode=args.user_mode, note='Idle system sleep inhibited; no manual system sleep requested.'))
        os.sync()
        print('现在仅关闭屏幕。' + ('30秒后将使用短暂用户活动断言自动尝试点亮。' if args.auto_wake else '30秒后按一次普通按键尝试点亮。') + '请不要合盖、选择睡眠或按电源键。', flush=True)
        print('若画面卡住，请等待至少150秒再处理；本脚本会继续采集。若重启，回来执行本脚本的 after。', flush=True)
        rc, data = case.command(['/usr/bin/pmset', 'displaysleepnow'], 15)
        case.write(run / 'display-command-return.json', dict(time=case.now(), exit_code=rc, output=data.decode(errors='replace')))
        if rc:
            sys.exit('关闭显示命令失败，已保存返回信息。')
        started = time.monotonic()
        deadline = started + 120
        wake_requested = False
        while time.monotonic() < deadline:
            if args.auto_wake and not wake_requested and time.monotonic() - started >= 30:
                wake_requested = True
                rc, wake_data = case.command(['/usr/bin/caffeinate', '-u', '-t', '2'], 8)
                case.write(run / 'automatic-display-wake.json', dict(time=case.now(), exit_code=rc, output=wake_data.decode(errors='replace'), note='User activity assertion; no claim of physical key or ACPI wake.'))
                print('已尝试自动点亮；继续采集。', flush=True)
            if inhibitor.poll() is not None:
                case.write(run / 'inhibitor-ended-early.json', dict(time=case.now(), exit_code=inhibitor.returncode))
                break
            time.sleep(1)
        collect_after(run)
        print('显示测试结束。临时断言即将释放，未修改 EFI、驱动或持久电源设置。', flush=True)
    finally:
        (live / 'stop').write_text('显示测试结束或中止\n')
        if inhibitor.poll() is None:
            inhibitor.terminate()
            inhibitor.wait(timeout=5)
if __name__ == '__main__':
    main()
