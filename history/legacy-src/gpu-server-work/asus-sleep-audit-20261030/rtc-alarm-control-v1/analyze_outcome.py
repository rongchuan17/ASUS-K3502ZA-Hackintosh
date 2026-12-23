"""Bind the completed control to its qualified boot and native failure evidence."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import plistlib
import re

ROOT = Path(__file__).resolve().parent


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def main():
    out = Path((ROOT / 'latest-outcome.txt').read_text().strip())
    q = out.parent
    ready = json.loads((q / 'sleep-ready.json').read_text())
    capture = json.loads((out / 'collection.json').read_text())
    trial, recovery = ready['qualified_boot_uuid'], capture['current_boot_uuid']
    events = json.loads((out / 'power-window.txt').read_text())
    kernel_uuid = '1291D44A-C0CD-3AC7-A9E4-CA2749B33959'
    rtc_uuid = '0774141D-5C4D-3358-9664-E597F882147A'
    assert capture['new_boot_observed'] and capture['baseline_verification']['runtime_baseline_passed']
    assert capture['baseline_verification']['full_efi_baseline_plus_inactive_inspector_match']
    assert ready['runtime_status'] == [1, 32, 1, 1, 1, 15, 0, 0]
    preflight = sorted(q.glob('preflight-*.json'))[-1]
    pre = json.loads(preflight.read_text())
    assert pre['boot_uuid'] == trial and pre['status'] == ready['runtime_status']

    def rtc_rows(boot):
        return [e for e in events if e.get('bootUUID') == boot and e.get('processID') == 0
                and e.get('senderImageUUID') == rtc_uuid and e.get('processImageUUID') == kernel_uuid]

    rtc_before, rtc_after = rtc_rows(trial), rtc_rows(recovery)
    trace_before = [e for e in rtc_before if 'registered tracepoint handler' in e['eventMessage']]
    trace_after = [e for e in rtc_after if 'registered tracepoint handler' in e['eventMessage']]
    assert len(trace_before) == len(trace_after) == 1
    assert trace_before[0]['eventMessage'].endswith('0x00000000 0x00000000')
    assert trace_after[0]['eventMessage'].endswith('0x00000000 0x0000001f')
    root = plistlib.loads((out / 'pm-root.txt').read_bytes())[0]
    assert root['PMStatusCode'] == 31
    reports = sorted((out / 'reports').glob('*.diag'))
    assert len(reports) == 1
    report = reports[0].read_text()
    assert 'Failure code:: 0x00000000 0x0000001f' in report and 'Please IGNORE the below stackshot' in report

    def reduced(e):
        return {k: e.get(k) for k in ('timestamp', 'bootUUID', 'processID', 'processImageUUID', 'senderImageUUID', 'eventMessage')}

    kernel_failures = [e for e in events if e.get('bootUUID') == recovery and e.get('processID') == 0
                       and e.get('processImageUUID') == kernel_uuid and 'Sleep failure code' in e.get('eventMessage', '')]
    software_requests = [e for e in events if e.get('bootUUID') == trial and e.get('processID') == 0
                         and e.get('processImageUUID') == kernel_uuid and 'sleep reason Software Sleep' in e.get('eventMessage', '')]
    pmset = (out / 'pmset-log.txt').read_text().splitlines()
    interval = [s for s in pmset if s.startswith('2026-11-01 21:') and '21:37:' <= s[11:19] < '21:38:50']
    entry = [s for s in interval if 'Entering Sleep state' in s]
    wakes = [s for s in interval if 'Wake Requests' in s]
    assert len(entry) == 1 and entry[0].startswith('2026-11-01 21:38:09')
    assert 'Using AC (Charge:100%)' in entry[0]
    assert len(wakes) == 1
    wake_times = re.findall(r'wakeAt=(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)', wakes[0])
    assert min(wake_times) == '2026-11-01 22:08:09'
    system = (out / 'system.txt').read_text()
    assert 'Sun Nov  1 21:38:50 2026' in system
    save(out / 'native-rtc-trial.json', [reduced(e) for e in rtc_before])
    save(out / 'native-rtc-recovery.json', [reduced(e) for e in rtc_after])
    save(out / 'trial-requests.json', [reduced(e) for e in software_requests])
    save(out / 'native-failure-events.json', [reduced(e) for e in kernel_failures])
    (out / 'pmset-trial-events.txt').write_text('\n'.join(s for s in interval if any(x in s for x in ('Notification', 'Entering Sleep', 'Wake Requests'))) + '\n')
    result = {
        'case_uuid': ready['case_uuid'], 'trial_boot_uuid': trial, 'recovery_boot_uuid': recovery,
        'startup_live_code_and_four_checksum_guards_verified': True,
        'final_same_boot_preflight': str(preflight), 'disk_baseline_restored_before_trial': True,
        'user_report': 'automatically restarted after sleep',
        'recovery_route_and_daily_functions_confirmed': True,
        'software_sleep_request_events': [reduced(e) for e in software_requests],
        'initial_request_note': '21:37:37 request followed by display-on at21:37:42; no Entering Sleep entry for that request. Do not count it as a successful cycle or assume why it was interrupted.',
        'observed_full_entry_count': 1,
        'final_request_local': software_requests[-1]['timestamp'],
        'pmset_entry_local': '2026-11-01T21:38:09+08:00',
        'recovery_kernel_boot_local': '2026-11-01T21:38:50+08:00',
        'entry_to_new_boot_seconds': 41,
        'interval_is_precise_reset_latency_or_watchdog_period': False,
        'earliest_logged_sleep_wake_request_local': min(wake_times),
        'logged_scheduled_wake_is_later_than_new_kernel': True,
        'pretrial_native_saved_status': [0, 0], 'postreset_native_saved_status': [0, 31],
        'postreset_root_PMStatusCode': 31, 'new_failure_report_status': [0, 31],
        'new_failure_report': str(reports[0]),
        'failure_stack_usable': False, 'dmesg_unavailable': 'sudo needs administrator authentication; not evidence that no panic occurred',
        'rtc_return_proven': False, 'hardware_S3_entry_proven': False,
        'conclusion': 'Bypassing the exact post-1F late wake-alarm branch alone did not repair sleep. With live code qualification, execution of that specific bypassed branch is not required for this reset outcome. This is not an exclusion of RTC trace internals, earlier alarms, all RTC, ACPI, GPU, or early resume.',
        'temporary_control_withdrawn_by_recovery_boot': True,
        'current_baseline_verification': capture['baseline_verification'],
        'sleep_authorization_consumed': 1, 'identical_retries_stopped': True,
        'power_actions_by_agent': [], 'physical_writes_during_collection': []
    }
    save(out / 'analysis.json', result)
    now = datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
    auth = json.loads((ROOT / 'authorization.json').read_text())
    auth.update({'sleep_actions_consumed': 1, 'outcome': str(out / 'analysis.json'), 'case_closed': True, 'closed_local': now})
    save(ROOT / 'authorization.json', auth)
    status_path = ROOT.parent / 'current-status.json'
    status = json.loads(status_path.read_text())
    status.update({'updated_local': now, 'boot_session': recovery, 'latest_observed_boot_session': recovery,
                   'sleep_authorized': False, 'sleep_test_authorized': False, 'pending_normal_boot_qualification': False,
                   'pending_sleep_consent': {'status': 'consumed_case_closed', 'case_uuid': ready['case_uuid'], 'record': str(ROOT / 'authorization.json')},
                   'latest_readonly_evidence': str(out), 'latest_sleep_analysis': str(out / 'analysis.json')})
    status['rtc_alarm_control_v1'].update({'phase': 'failed_single_trial_closed_baseline_restored_in_memory_and_disk',
        'sleep_authorized': False, 'sleep_tests_observed': 1, 'sleep_actions_consumed': 1,
        'sleep_wake_qualified': False, 'recovery_boot_uuid': recovery, 'live_control_active_until_next_boot': False,
        'runtime_baseline_restored': True, 'outcome': str(out / 'analysis.json'), 'identical_retries_stopped': True,
        'daily_functions_after_recovery_confirmed': True})
    status['next'] = 'Do not repeat RTCAlarmControl-v1. Exact bypass failed with new1F and baseline restored. Continue independent offline review; no remaining sleep authorization and no new physical EFI write authorization.'
    save(status_path, status)
    print(json.dumps({'out': str(out), 'trial_failed': True, 'original_runtime_restored': True,
                      'native_status_changed_zero_to_1f': True, 'observed_full_entries': 1,
                      'case_closed': True, 'agent_power_actions': []}))


if __name__ == '__main__':
    main()
