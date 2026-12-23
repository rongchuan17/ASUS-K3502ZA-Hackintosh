#!/usr/bin/env python3
"""Read current bounded IOReg records; no EFI writes or power operations."""
import datetime
import importlib.util
import json
from pathlib import Path
import plistlib
import re
import shutil
import subprocess


def run(args):
    r = subprocess.run(args, capture_output=True, timeout=25)
    return r.returncode, r.stdout, r.stderr


def main():
    root = Path(__file__).resolve().parent
    dest = root / ('live-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    dest.mkdir()
    spec = importlib.util.spec_from_file_location('decode_image', root/'decode-image.py')
    decoder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(decoder)
    status, out, err = run(['/usr/sbin/ioreg', '-a', '-l', '-d', '1', '-p', 'IOService'])
    if status == 0:
        (dest/'ioreg-root.plist').write_bytes(out)
        tree = plistlib.loads(out)
        data = tree[0] if isinstance(tree, list) else tree
    else:
        # Some restricted environments cannot use ioreg's archive option.
        status, out, err = run(['/usr/sbin/ioreg', '-rd1', '-c', 'IORegistryEntry', '-l'])
        if status:
            raise RuntimeError(err.decode(errors='replace'))
        (dest/'ioreg-root.txt').write_bytes(out)
        text = out.decode(errors='replace')
        data = {k: bytes.fromhex(v) for k, v in
                re.findall(r'"(asus-bcs-[^"]+)" = <([0-9a-fA-F]+)>', text)}
        build = re.search(r'"asus-bcs-build" = "([^"]+)"', text)
        data['asus-bcs-build'] = build[1] if build else 'missing'
        flag = re.search(r'"asus-bcs-batch-copy" = (Yes|No)', text)
        data['asus-bcs-batch-copy'] = flag[1]=='Yes' if flag else None
        route = re.search(r'"asus-bcs-legacy-route" = (Yes|No)', text)
        data['asus-bcs-legacy-route'] = route[1]=='Yes' if route else None
    summary = {'build': data.get('asus-bcs-build', 'missing'), 'image_trace_present': False, 'batch_copy_available': data.get('asus-bcs-batch-copy'), 'batch_trace_present': False, 'legacy_route': data.get('asus-bcs-legacy-route')}
    for key in ('asus-bcs-image-v5', 'asus-bcs-lifecycle-v1', 'asus-bcs-ring-v1',
                'asus-bcs-csb-v2', 'asus-bcs-submit-v3', 'asus-bcs-batch-v8'):
        if isinstance(data.get(key), bytes):
            (dest/(key+'.bin')).write_bytes(data[key])
    if 'asus-bcs-image-v5' in data:
        decoded = decoder.decode(data['asus-bcs-image-v5'])
        (dest/'image-timeline.json').write_text(json.dumps(decoded, indent=2)+'\n')
        summary['image_trace_present'] = True
        summary['reserved_count'] = decoded['reserved_count']
        summary['committed_count'] = len(decoded['records'])
    if isinstance(data.get('asus-bcs-batch-v8'), bytes):
        spec = importlib.util.spec_from_file_location('decode_batch', root/'decode-batch.py')
        batch_decoder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(batch_decoder)
        batch = batch_decoder.decode(data['asus-bcs-batch-v8'])
        (dest/'batch-payload.json').write_text(json.dumps(batch, indent=2)+'\n')
        summary['batch_trace_present'] = True
        summary['batch_records'] = len(batch['records'])
    for name, args in [('system.txt', ['/usr/sbin/sysctl', 'kern.bootsessionuuid', 'kern.boottime', 'kern.bootargs']),
                       ('loaded-kexts.txt', ['/usr/bin/kmutil', 'showloaded', '--list-only'])]:
        status, out, err = run(args)
        (dest/name).write_bytes(out+err)
        summary[name+'_status'] = status
    reports = Path('/Library/Logs/DiagnosticReports')
    for path in sorted(reports.glob('*.gpuRestart'), key=lambda x:x.stat().st_mtime, reverse=True)[:3]:
        try:
            shutil.copyfile(path, dest/path.name)
        except OSError as error:
            (dest/'report-read-error.txt').write_text(str(error))
    summary['report_note'] = 'Reports may be historical; correlate filename time with verified boot time and UUID.'
    (dest/'collection-status.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2)+'\n')
    print(dest)
    print('Read-only collection complete; inspect collection-status.json for trace availability.')


if __name__ == '__main__':
    main()
