"""Read current identity and published RAM-only PM metadata; no power actions."""
import datetime
import json
from pathlib import Path
import re
import struct
import subprocess
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
expected = json.loads((HERE / 'identity.json').read_text())['candidate_uuid']
result = {'captured_local': datetime.datetime.now(ZoneInfo('America/Los_Angeles')).isoformat(),
          'expected_candidate_uuid': expected, 'power_action': False}
for name, argv in [('boot', ['sysctl', 'kern.boottime', 'kern.bootsessionuuid', 'kern.bootargs']),
                   ('loaded', ['kmutil', 'showloaded', '--list-only'])]:
    p = subprocess.run(argv, capture_output=True, text=True)
    text = p.stdout
    if name == 'loaded':
        text = '\n'.join(x for x in text.splitlines() if any(s in x for s in ['NootedGreen', 'Lilu', 'AppleIntelTGLGraphics']))
    result[name] = {'returncode': p.returncode, 'stdout': text, 'stderr': p.stderr}
result['candidate_loaded'] = expected in result['loaded']['stdout']
p = subprocess.run(['ioreg', '-p', 'IOService', '-l', '-d', '1'], capture_output=True, text=True)
raw = '\n'.join(x for x in p.stdout.splitlines() if '"asus-pmgate-' in x or '"asus-sleepdiag-build"' in x)
result['root_properties'] = raw

def blob(name, length):
    m = re.search(r'"' + re.escape(name) + r'"\s*=\s*<([0-9a-fA-F ]+)>', raw)
    if not m:
        return None
    b = bytes.fromhex(m[1])
    if len(b) != length:
        raise ValueError(name + ': unsupported published size ' + str(len(b)))
    return b

try:
    b = blob('asus-pmgate-state', 24)
    if b:
        word, ready, phase = struct.unpack('<3Q', b)
        result['gate'] = {'closed': bool(word >> 63), 'epoch': (word >> 32) & 0x7fffffff,
                          'active': word & 0xffffffff, 'ready_epoch': ready >> 32,
                          'ready_bits': ready & 0xffffffff, 'phase_epoch': phase >> 32,
                          'phase_code': phase & 0xffffffff}
    b = blob('asus-pmgate-diag', 120)
    if b:
        v = struct.unpack('<4I12Q2I', b)
        result['diag'] = dict(zip(['version', 'bytes', 'enabled', 'routes', 'admitted_emr', 'admitted_fw',
                                  'denied_emr', 'denied_fw', 'completed_emr', 'completed_fw', 'sleep_calls',
                                  'drained', 'wake_returns', 'engine_start_observations', 'reopened', 'drain_ns',
                                  'will_copied', 'did_copied'], v))
except ValueError as e:
    result['decode_error'] = str(e)
result['note'] = 'Published live RAM snapshot may tear; absence is not proof of an unexecuted path. Engine observation alone is not gate reopening or system sleep success.'
out = HERE / ('loaded-check-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S') + '.json')
out.write_text(json.dumps(result, ensure_ascii=False, indent=2))
print(json.dumps(result, ensure_ascii=False, indent=2))
print('Saved:', out)
