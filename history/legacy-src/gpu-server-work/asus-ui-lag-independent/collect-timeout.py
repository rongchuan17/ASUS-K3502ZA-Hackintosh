"""Bounded read-only collection for UI-timeout candidate; never power/EFI writes."""
import datetime
import hashlib
import json
from pathlib import Path
import plistlib
import struct
import subprocess

ROOT = Path(__file__).resolve().parent

def decode(data):
    if len(data) != 2848:
        raise ValueError(f'Unexpected diagnostic size {len(data)}')
    magic, version, capacity, next_slot, size, busy, _, _ = struct.unpack_from('<8I', data)
    if (magic, version, capacity, size) != (0x31474955, 1, 8, 352):
        raise ValueError('Unsupported ABI')
    result = {'reserved': next_slot, 'busy_skips': busy, 'records': []}
    def stamp(offset):
        v = struct.unpack_from('<6Q8I', data, offset)
        names = ['ns', 'flags', 'machine', 'accelerator', 'scheduler', 'scheduler_vtable',
                 'valid', 'count', 'display_min', 'display_max', 'submitted', 'returned', 'cached', 'reserved']
        s = dict(zip(names, v))
        if s['valid'] & 2:
            s['scheduler_type'] = (s['flags'] >> 23) & 7
            s['sci_mapping'] = bool(s['flags'] & 0x18000)
        if s['valid'] & 12 == 12:
            s['submitted_minus_returned_signed'] = ((s['submitted']-s['returned']+0x80000000)&0xffffffff)-0x80000000
        return s
    def context(offset):
        return dict(zip(['object','channel','ring','valid','id','channel_index','ring_index'],
                        struct.unpack_from('<3Q4I',data,offset)))
    for i in range(min(next_slot, capacity)):
        offset = 32+i*size
        begin,index = struct.unpack_from('<2I',data,offset)
        returned,active_calls,end = struct.unpack_from('<Q2I',data,offset+336)
        record = {'slot':i,'committed':begin==end==i+1,'index':index}
        if not record['committed']:
            result['records'].append(record)
            continue
        a = struct.unpack_from('<9Q4I',data,offset+168)
        record.update(before=stamp(offset+8),after=stamp(offset+88),
                      result_identity=returned,active_calls=active_calls)
        record['active'] = dict(zip(['scheduler','streamer','descriptor','elapsed','slot0_first',
            'slot0_second','slot1_first','slot1_second','progress','valid','engine','current','descriptor_engine'],a))
        record['active'].update(first=context(offset+256),second=context(offset+296))
        record['native_call_duration_ns'] = record['after']['ns']-record['before']['ns']
        record['check_progress_calls'] = record['before']['reserved']
        record['check_progress_result_code'] = record['after']['reserved']
        result['records'].append(record)
    return result

def main():
    dest = ROOT/('live-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    dest.mkdir()
    commands = {
        'ioreg-root.plist':['/usr/sbin/ioreg','-a','-l','-d','1','-p','IOService'],
        'ioreg-accelerator.plist':['/usr/sbin/ioreg','-a','-r','-c','IntelAccelerator','-l'],
        'system.txt':['/usr/sbin/sysctl','kern.boottime','kern.bootsessionuuid','kern.bootargs'],
        'loaded-kexts.txt':['/usr/bin/kmutil','showloaded','--list-only'],
        'restarts.log':['/usr/bin/log','show','--last','3m','--style','compact','--predicate',
            'process == "kernel" AND (eventMessage CONTAINS "GPURestart" OR eventMessage CONTAINS "no channel associated" OR eventMessage CONTAINS "Signaling hardware error")']}
    status = {}
    for name,args in commands.items():
        try:
            r = subprocess.run(args,capture_output=True,timeout=30)
            (dest/name).write_bytes(r.stdout)
            (dest/(name+'.stderr')).write_bytes(r.stderr)
            status[name] = r.returncode
        except subprocess.TimeoutExpired:
            status[name] = 'timeout'
    if status['ioreg-root.plist'] == 0:
        root = plistlib.loads((dest/'ioreg-root.plist').read_bytes())
        if isinstance(root,list): root=root[0]
        status['installed'] = root.get('asus-ui-timeout-installed')
        raw = root.get('asus-ui-timeout-v1')
        if isinstance(raw,bytes):
            (dest/'asus-ui-timeout-v1.bin').write_bytes(raw)
            (dest/'timeouts.json').write_text(json.dumps(decode(raw),indent=2)+'\n')
    (dest/'status.json').write_text(json.dumps(status,indent=2)+'\n')
    hashes = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.iterdir() if p.is_file()}
    (dest/'sha256.json').write_text(json.dumps(hashes,indent=2)+'\n')
    print(dest)
    print(json.dumps(status))

if __name__ == '__main__':
    main()
