#!/usr/bin/env python3
"""只读核对 S3 是否实际加载；不安装驱动、不操作电源。"""
import argparse, datetime, hashlib, json, pathlib, subprocess
from power_trace_s3 import decode
ROOT = pathlib.Path(__file__).resolve().parent

def run(cmd):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        return p.returncode, p.stdout.decode(errors='replace')
    except subprocess.TimeoutExpired:
        return 124, '命令超时'

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=pathlib.Path, help='可选；新建目录保存只读核对结果')
    args = parser.parse_args()
    identity = json.loads((ROOT / 'build-identity.json').read_text())
    collected = {name: run(cmd) for name, cmd in [
        ('registry-root', ['/usr/sbin/ioreg', '-lw0', '-d', '1']),
        ('loaded-kexts', ['/usr/bin/kmutil', 'showloaded']),
        ('system', ['/usr/sbin/sysctl', 'kern.bootargs', 'kern.boottime', 'kern.bootsessionuuid']),
    ]}
    registry = collected['registry-root'][1]
    checks = dict(reads_ok=all(rc == 0 for rc, data in collected.values()),
                  driver_uuid_loaded=identity['uuid'] in collected['loaded-kexts'][1],
                  target_accelerator_uuid_loaded=identity['expected_tgl_accelerator_uuid'] in collected['loaded-kexts'][1],
                  build_marker='"asus-sleepdiag-build" = "s3-v10-base"' in registry,
                  nvram_patch_applied='"asus-sleepdiag-nvramfix-state" = "applied"' in registry,
                  route_mask='"asus-power-routes-s3" = 63' in registry)
    try:
        trace = decode(registry)
        checks['trace_readable'] = True
        checks['progress_views_present'] = set(trace['live_counters']) == {'push', 'submit', 'csbskip'}
    except ValueError as e:
        trace = dict(error=str(e))
        checks['trace_readable'] = False
        checks['progress_views_present'] = False
    cfg = pathlib.Path('/Volumes/OC/EFI/OC/config.plist')
    summary = dict(time=datetime.datetime.now().astimezone().isoformat(), checks=checks,
                   diagnostic_ready=all(checks.values()), expected_driver_uuid=identity['uuid'],
                   efi_config_sha256=hashlib.sha256(cfg.read_bytes()).hexdigest() if cfg.exists() else None,
                   note='只代表当前启动的诊断记录是否就绪，不代表睡眠修复成功，也不授权电源测试。')
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        for name, (rc, data) in collected.items():
            (args.out / (name + '.txt')).write_text(data)
        (args.out / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
        (args.out / 'power-trace-s3.json').write_text(json.dumps(trace, ensure_ascii=False, indent=2) + '\n')
    print('诊断记录已就绪。' if summary['diagnostic_ready'] else '诊断尚未就绪；未进行任何电源测试。')
    print(json.dumps(summary, ensure_ascii=False, indent=2))
if __name__ == '__main__':
    main()
