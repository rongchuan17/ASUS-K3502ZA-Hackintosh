"""解析 S3 内存记录；只读取传入文本，不操作电源或驱动。"""
import argparse, json, pathlib, re, struct
EVENTS = {
    1: 'trace-published', 70: 'accelerator-power-entry', 71: 'accelerator-power-return',
    72: 'accelerator-will-sleep-entry', 73: 'accelerator-will-sleep-return',
    74: 'accelerator-did-wake-entry', 75: 'accelerator-did-wake-return',
    80: 'scheduler-will-sleep-entry', 81: 'scheduler-will-sleep-return',
    82: 'scheduler-did-wake-entry', 83: 'scheduler-did-wake-return',
    84: 'scheduler-reset-on-wake-entry', 85: 'scheduler-reset-on-wake-return',
    90: 'scheduler-pause-entry', 91: 'scheduler-pause-return',
    92: 'scheduler-resume-entry', 93: 'scheduler-resume-return',
    100: 'framebuffer-request-progress', 101: 'framebuffer-native-return-progress',
}
PROGRESS = {90, 91, 92, 93, 100, 101}
def decode(text):
    m = re.search(r'"asus-power-trace-s3"\s*=\s*<([0-9a-fA-F ]+)>', text)
    if not m:
        raise ValueError('未找到 S3 记录属性')
    data = bytes.fromhex(m[1])
    if len(data) != 5152:
        raise ValueError('S3 记录长度不匹配')
    magic, version, capacity, next_sequence, size, *unused = struct.unpack_from('<8I', data)
    if (magic, version, capacity, size) != (0x33505341, 3, 128, 40):
        raise ValueError('S3 记录头不匹配')
    events = []
    for i in range(capacity):
        seq, event, ns, tag, a, b, c, end, reserved = struct.unpack_from('<IIQ6I', data, 32 + i * 40)
        if not seq or seq != end or seq > next_sequence or next_sequence - seq >= capacity:
            continue
        item = dict(sequence=seq, event_id=event, event=EVENTS.get(event, 'unknown-' + str(event)),
                    uptime_ns=ns, object_tag=tag, arg0=a, arg1=b, arg2=c)
        if event in PROGRESS:
            item['counters'] = dict(scheduler_push=a, command_stream_submit=b, csb_guard_skip=c)
        elif event in {70, 71}:
            item['requested_power_state'] = a
            if event == 71:
                item['ior_return_hex'] = '0x%08x' % b
        events.append(item)
    counters = {}
    for name in ['push', 'submit', 'csbskip']:
        match = re.search(r'"asus-power-' + name + r'-s3"\s*=\s*<([0-9a-fA-F ]+)>', text)
        if match:
            raw = bytes.fromhex(match[1])
            if len(raw) != 4:
                raise ValueError('S3 计数器长度不匹配：' + name)
            counters[name] = struct.unpack('<I', raw)[0]
    return dict(version=version, next_sequence=next_sequence, live_counters=counters,
                events=sorted(events, key=lambda x: x['sequence']),
                note='仅存在于当前启动的内存；缺失事件不证明未执行。对象标签可能碰撞。并发快照可能不完整。')
if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input', type=pathlib.Path, help='已保存的 ioreg 根节点文本')
    p.add_argument('--out', type=pathlib.Path, help='可选的输出 JSON 文件')
    args = p.parse_args()
    result = json.dumps(decode(args.input.read_text()), ensure_ascii=False, indent=2) + '\n'
    if args.out:
        args.out.write_text(result)
    else:
        print(result, end='')
