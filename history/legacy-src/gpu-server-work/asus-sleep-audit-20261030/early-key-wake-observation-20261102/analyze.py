"""Reconstruct historical early-key and late-sleep phases; no system mutations."""
from pathlib import Path
import json,datetime,hashlib
ROOT=Path(__file__).resolve().parent;AUDIT=ROOT.parent
alarm=AUDIT/'rtc-alarm-control-v1/qualification-20261101-212739/after-20261101-214441/power-window.txt'
trace=AUDIT/'rtc-trace-control-v1/qualification-20261101-223000/after-20261101-224517/power-window.txt'
events=json.loads(alarm.read_text());pm=(ROOT/'pmset-log.txt').read_text().splitlines()
def event(prefix,term,items=events):
    hits=[e for e in items if e.get('timestamp','').startswith(prefix) and term in e.get('eventMessage','')]
    assert hits,(prefix,term)
    return {k:hits[0].get(k) for k in ['timestamp','bootUUID','eventMessage']}
def pm_line(prefix,term):
    hits=[s for s in pm if s.startswith(prefix) and term in s];assert hits,(prefix,term);return hits[0]
def seconds(a,b):
    return (datetime.datetime.strptime(b,'%Y-%m-%d %H:%M:%S.%f%z')-datetime.datetime.strptime(a,'%Y-%m-%d %H:%M:%S.%f%z')).total_seconds()
early={
 'request':event('2026-11-01 21:37:37','changePowerStateWithOverrideTo(SLEEP_STATE'),
 'cpu_assertion_prevents_sleep':event('2026-11-01 21:37:37','System sleep prevented by kPMCPUAssertion'),
 'activity_fullwake':event('2026-11-01 21:37:42','Requesting full wake due to dark wake activity tickle'),
 'keyboard':pm_line('2026-11-01 21:37:42','product:Keyboard'),
 'display_off':pm_line('2026-11-01 21:37:37','Display is turned off'),
 'display_on':pm_line('2026-11-01 21:37:42','Display is turned on')}
early['request_to_activity_seconds']=seconds(early['request']['timestamp'],early['activity_fullwake']['timestamp'])
early['entering_sleep_records_before_display_on']=[s for s in pm if s[:19]>='2026-11-01 21:37:37' and s[:19]<='2026-11-01 21:37:42' and 'Entering Sleep state' in s]
assert not early['entering_sleep_records_before_display_on']
late={
 'request':event('2026-11-01 21:37:54','changePowerStateWithOverrideTo(SLEEP_STATE'),
 'cpu_assertion_prevents_sleep':event('2026-11-01 21:37:55','System sleep prevented by kPMCPUAssertion'),
 'linger_created':pm_line('2026-11-01 21:37:54','Created InternalPreventSleep'),
 'linger_timed_out':pm_line('2026-11-01 21:38:09','TimedOut InternalPreventSleep'),
 'entering_sleep':pm_line('2026-11-01 21:38:09','Entering Sleep state'),
 'reported_failure_on_next_boot':event('2026-11-01 21:38:54','Sleep failure code 0x00000000 0x0000001f')}
trace_events=json.loads(trace.read_text())
trace_request=event('2026-11-01 22:37:08','changePowerStateWithOverrideTo(SLEEP_STATE',trace_events)
trace_enter=pm_line('2026-11-01 22:37:24','Entering Sleep state')
selected=[s for s in pm if '2026-11-01 21:37:'==s[:17] or '2026-11-01 21:38:'==s[:17] or ('2026-11-01 22:37:'==s[:17] and any(t in s for t in ['Notification','Entering Sleep state','darkwakelinger']))]
(ROOT/'historical-pmset-phases.txt').write_text('\n'.join(selected)+'\n')
result={
 'user_observation_source':'Historical recollection, confirmed not a new test',
 'early_return_example':early,'later_failure_example':late,
 'independent_last_trace_trial':{'request':trace_request,'entering_sleep':trace_enter},
 'conclusion':'A retained early-key example is a dark-to-full return while kPMCPUAssertion prevents platform sleep. It is not verified S3 entry/wake.',
 'limitations':['No timestamp associates the recalled red flash with a specific stored log event.',
                'Cannot generalize one retained early-return example to every historical attempt.',
                'Entering Sleep is an OS log marker, not independent proof of ACPI S3 entry.',
                'Code 1F and reset timing do not identify a driver or firmware root cause.'],
 'source_hashes':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [alarm,trace,ROOT/'pmset-log.txt',ROOT/'user-observation.json']},
 'power_actions':[],'physical_writes':[]}
(ROOT/'analysis.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'early_key_seconds':early['request_to_activity_seconds'],'early_entering_sleep_records':len(early['entering_sleep_records_before_display_on']),
 'late_request':late['request']['timestamp'],'late_entering_sleep':late['entering_sleep'][:95],
 'last_trace_request':trace_request['timestamp'],'last_trace_entering_sleep':trace_enter[:95]},ensure_ascii=False,indent=2))
