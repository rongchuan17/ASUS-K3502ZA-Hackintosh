#!/usr/bin/env python3
"""Collect raw fan fields from the already loaded diagnostic driver. No preset writes."""
from pathlib import Path
import datetime
import json
import os
import subprocess
import time

BASE = Path(__file__).resolve().parent
CLI = BASE / 'build/asusfan'
BUILD = 'k35fan-v1.1-raw-telemetry'


def query(command):
    result = subprocess.run([str(CLI), command], capture_output=True, text=True, timeout=5)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or 'Driver request failed.')
    return json.loads(result.stdout)


def main():
    if os.geteuid() != 0:
        raise RuntimeError('Administrator authorization is required; no request was sent.')
    # snapshot is passive even when root. Refuse an old or unrelated driver
    # before sending the diagnostic command.
    initial = query('snapshot')
    if initial.get('Build') != BUILD or not initial.get('FirmwareMatched'):
        raise RuntimeError('Expected diagnostic driver is not loaded; no telemetry request was sent.')
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    case = BASE / 'cases' / ('raw-' + stamp)
    case.mkdir(parents=True, exist_ok=False)
    samples = []
    report = {'status': 'collecting', 'initial_cached_state': initial,
              'preset_commands_sent': False, 'rpm_validated': False, 'samples': samples}
    try:
        for index in range(5):
            item = query('telemetry')
            if item.get('Build') != BUILD or item.get('RPMValidated') is not False:
                raise RuntimeError('Unexpected telemetry format.')
            samples.append({'utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                            'data': item})
            (case / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
            if index < 4:
                time.sleep(2)
        report['status'] = 'raw-fields-collected-not-yet-validated-as-rpm'
    except Exception as error:
        report['status'] = 'collection-failed'
        report['error'] = str(error)
        raise
    finally:
        (case / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(case / 'result.json')


if __name__ == '__main__':
    main()
