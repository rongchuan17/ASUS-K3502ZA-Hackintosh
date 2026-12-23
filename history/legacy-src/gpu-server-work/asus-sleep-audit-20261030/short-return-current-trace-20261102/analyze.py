from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import json

p=Path(__file__).resolve().parent
q=Path((p/'latest-after.txt').read_text().strip())
b=Path((p/'latest-before.txt').read_text().strip())
after=json.loads((q/'snapshot.json').read_text())
before=json.loads((b/'snapshot.json').read_text())
assert after['same_boot'] and after['trace_window_complete'] and all(after['checks'].values())
ev=after['new_events']
assert [e['event'] for e in ev]==[50,53,50,55]
selected=json.loads((q/'power-selected.json').read_text())
cpu=[r for r in selected if 'System sleep prevented by kPMCPUAssertion' in r['eventMessage']]
wake=[r for r in selected if 'Requesting full wake due to dark wake activity tickle' in r['eventMessage']]
assert len(cpu)==len(wake)==1
now=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
r={'recorded_local':now,'case_uuid':'6cd974b3-5afe-42ef-9fb2-6b09cf1b3697',
   'phase':'closed_successful_early_return_no_full_sleep','before':str(b),'after':str(q),
   'boot_uuid':after['boot_uuid'],'same_boot':True,'user_report':'completed, no restart',
   'S2_sequence_before':10,'S2_sequence_after':14,'new_events':ev,
   'early_backlight_interval_seconds':(ev[3]['uptime_ns']-ev[1]['uptime_ns'])/1e9,
   'stats_before':before['stats'],'stats_after':after['stats'],
   'cpu_assertion_event':cpu[0],'activity_full_wake_request':wake[0],
   'EnteringSleep_in_selected_window':any('Entering Sleep' in x['eventMessage'] for x in selected),
   'new_reports':after['new_reports'],'all_after_checks_passed':True,
   'full_S3_success_proven':False,'failed_sleep_state0_branch_observed':False,
   'remaining_authorized_attempts':0,'power_actions_by_assistant':[],
   'physical_EFI_writes':[],'sleep_fixed':False}
(p/'analysis.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
c=json.loads((p/'case.json').read_text())
c.update({'phase':r['phase'],'result':str(p/'analysis.json'),'remaining_authorized_attempts':0,
          'manual_recovery_authorized_for_this_case':False})
(p/'case.json').write_text(json.dumps(c,ensure_ascii=False,indent=2)+'\n')
s=p.parent/'current-status.json'
d=json.loads(s.read_text())
d['short_return_current_trace_20261102'].update({'phase':r['phase'],'result':str(p/'analysis.json'),
    'report':str(p/'本轮结论.md'),'remaining_authorized_attempts':0,'sleep_fixed':False})
d['updated_local']=now
d['pending_sleep_consent']={'status':'consumed_case_closed','case_uuid':c['case_uuid'],'remaining_authorized_attempts':0}
d['authorization']='Early-return case6cd974b3 completed. No remaining sleep attempt or new EFI/module installation authorization.'
d['state']='42BDD same-boot early return captured: existing FB0 backlight-only2->1->2 path, SleepCount0, UserWakeCount1; CPU assertion prevented full sleep. Existing B366 guard and six repairs qualify. Full sleep root cause unresolved.'
d['next']='Prepare offline state0-only native framebuffer sleep candidate, preserving Doze behavior and original repairs. No further power test or EFI write authorized.'
s.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'early_return_closed':True,'sleep_count_after':0,'events':[50,53,50,55],'full_S3_proven':False}))
