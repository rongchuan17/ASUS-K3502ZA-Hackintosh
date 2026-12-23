#!/usr/bin/env python3
"""最多三分钟的只读采集；不关闭显示、不请求睡眠、不重启。"""
import argparse, datetime, json, os, pathlib, subprocess, time
from power_trace_s3 import decode as decode_power
from sleep_trace_s2 import decode as decode_framebuffer
ROOT = pathlib.Path(__file__).resolve().parent

def run(cmd):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=5)
        if p.returncode:
            raise ValueError(p.stdout.decode(errors='replace')[:300])
        return p.stdout.decode(errors='replace')
    except subprocess.TimeoutExpired:
        raise ValueError('读取超时')

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def save(path, obj):
    with path.open('w') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write('\n');f.flush();os.fsync(f.fileno())

def append(f, obj):
    f.write(json.dumps(obj, ensure_ascii=False) + '\n');f.flush();os.fsync(f.fileno())

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=pathlib.Path, help='必须不存在的输出目录')
    parser.add_argument('--seconds', type=int, default=180)
    args = parser.parse_args()
    if not 1 <= args.seconds <= 180:
        parser.error('采集时长必须为1至180秒')
    args.out.mkdir(parents=True, exist_ok=False)
    identity = json.loads((ROOT / 'build-identity.json').read_text())
    try:
        registry = run(['/usr/sbin/ioreg', '-lw0', '-d', '1'])
        loaded = run(['/usr/bin/kmutil', 'showloaded'])
        boot = run(['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid']).strip()
        (args.out / 'registry-before.txt').write_text(registry)
        (args.out / 'loaded-before.txt').write_text(loaded)
        if identity['uuid'] not in loaded or identity['expected_tgl_accelerator_uuid'] not in loaded:
            raise ValueError('实际加载的驱动 UUID 不匹配')
        for marker in ['"asus-sleepdiag-build" = "s3-v10-base"', '"asus-sleepdiag-nvramfix-state" = "applied"', '"asus-power-routes-s3" = 63']:
            if marker not in registry:
                raise ValueError('实际诊断属性不匹配：' + marker)
        if set(decode_power(registry)['live_counters']) != {'push', 'submit', 'csbskip'}:
            raise ValueError('进度计数器不完整')
        decode_framebuffer(registry)
    except ValueError as e:
        save(args.out / 'not-ready.json', dict(time=now(), error=str(e)))
        raise SystemExit('未启动实时采集：' + str(e) + '。没有执行电源操作。')
    save(args.out / 'ready.json', dict(time=now(), boot_uuid=boot, seconds=args.seconds, pid=os.getpid()))
    print('实时采集已就绪；此脚本不触发任何电源测试。', flush=True)
    deadline = time.monotonic() + args.seconds
    seen = {'power': set(), 'framebuffer': set()}
    next_heartbeat = 0
    failures = 0
    with (args.out/'power-events.jsonl').open('a') as power, (args.out/'framebuffer-events.jsonl').open('a') as fb, (args.out/'heartbeat.jsonl').open('a') as heartbeat:
        while time.monotonic() < deadline and not (args.out/'stop').exists():
            start = time.monotonic()
            try:
                registry = run(['/usr/sbin/ioreg', '-lw0', '-d', '1'])
                p = decode_power(registry);f = decode_framebuffer(registry)
                for name, state, output in [('power', p, power), ('framebuffer', f, fb)]:
                    for event in state['events']:
                        key = (event['sequence'], event['uptime_ns'])
                        if key not in seen[name]:
                            append(output, dict(captured_utc=now(), **event));seen[name].add(key)
                if time.monotonic() >= next_heartbeat:
                    next_heartbeat = time.monotonic() + 1
                    append(heartbeat, dict(captured_utc=now(), boot_uuid=boot, power_next=p['next_sequence'], framebuffer_next=f['next_sequence'], counters=p['live_counters']))
                failures = 0
            except ValueError as e:
                failures += 1
                append(heartbeat, dict(captured_utc=now(), error=str(e), consecutive_failures=failures))
                if failures >= 10:
                    break
            time.sleep(max(0, 0.2-(time.monotonic()-start)))
    save(args.out/'finished.json', dict(time=now(), consecutive_failures=failures, power_events=len(seen['power']), framebuffer_events=len(seen['framebuffer'])))
    print('只读采集已结束：', args.out)
if __name__ == '__main__':
    main()
