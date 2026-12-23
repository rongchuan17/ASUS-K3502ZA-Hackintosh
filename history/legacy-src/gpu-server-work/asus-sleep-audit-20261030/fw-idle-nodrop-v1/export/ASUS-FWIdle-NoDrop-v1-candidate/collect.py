#!/usr/bin/env python3
"""Read-only current-boot qualification; no power, RTC, EFI or NVRAM writes."""
import datetime,json,plistlib,re,subprocess
from pathlib import Path
from zoneinfo import ZoneInfo
from native_rtc_decode import decode
from qualify_fw import qualify

def main():
    here=Path(__file__).resolve().parent
    out=here/('collected-'+datetime.datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S'))
    out.mkdir();statuses={}
    def run(name,argv,timeout=45):
        try:
            proc=subprocess.run(argv,capture_output=True,timeout=timeout)
            data=proc.stdout;error=proc.stderr;status=proc.returncode
        except subprocess.TimeoutExpired as exc:
            data=exc.stdout or b'';error=(exc.stderr or b'')+b'\nTIMEOUT\n';status=124
        (out/name).write_bytes(data);(out/(name+'.stderr')).write_bytes(error)
        statuses[name]=status;return data
    system=run('system.txt',['/usr/sbin/sysctl','kern.bootsessionuuid','kern.boottime','kern.uuid','kern.bootargs']).decode()
    loaded=run('loaded.txt',['/usr/bin/kmutil','showloaded','--list-only']).decode()
    root=run('root.plist',['/usr/sbin/ioreg','-a','-d1','-p','IOService','-l'])
    pm=run('power-root.plist',['/usr/sbin/ioreg','-a','-r','-c','IOPMrootDomain','-l'])
    fw=run('fw-state.txt',['/usr/sbin/sysctl','debug.ngreen_asus_fw_drop','debug.ngreen_asus_fw_route']).decode()
    acc=run('accelerator.plist',['/usr/sbin/ioreg','-a','-r','-c','IntelAccelerator','-l'])
    expected=json.loads((here/'expected-baseline.json').read_text())
    boot=re.search(r'^kern.bootsessionuuid: ([A-F0-9-]+)$',system,re.M)
    seconds=re.search(r'kern.boottime: \{ sec = (\d+),',system)
    if not boot or not seconds: raise ValueError('current boot identity/time unavailable; stop')
    boot_uuid=boot[1];epoch=int(seconds[1]);now=int(datetime.datetime.now().timestamp())
    if not 0<=now-epoch<86400: raise ValueError('qualification needs collection within 24h of boot; stop')
    # Explicit timezone offsets avoid dependence on host/date timezone settings.
    start=datetime.datetime.fromtimestamp(epoch-2,datetime.timezone.utc).strftime('%Y-%m-%d %H:%M:%S+0000')
    end=datetime.datetime.fromtimestamp(min(now,epoch+900),datetime.timezone.utc).strftime('%Y-%m-%d %H:%M:%S+0000')
    predicate='process == "kernel" AND (eventMessage CONTAINS[c] "RTC:" OR eventMessage CONTAINS[c] "PMRD:" OR eventMessage CONTAINS[c] "Sleep Wake failure")'
    logs=run('native-rtc.ndjson',['/usr/bin/log','show','--style','ndjson','--start',start,'--end',end,'--predicate',predicate]).decode(errors='replace')
    result=decode(logs,boot_uuid)
    roots=plistlib.loads(root);roots=roots[0] if isinstance(roots,list) else roots
    result.update(read_only=True,power_actions=[],boot_uuid=boot_uuid,command_status=statuses)
    result['module_uuid_checks']={k:any(k in line.split() and v in line for line in loaded.splitlines()) for k,v in expected['modules'].items()}
    result['withdrawn_observer_absent']=not any('org.asus.sleep.RTCObserve' in line.split() for line in loaded.splitlines())
    result['kernel_uuid_matches']=('kern.uuid: '+expected['kernel_uuid']) in system
    args=[line.split(':',1)[1].split() for line in system.splitlines() if line.startswith('kern.bootargs:')]
    result['boot_args_match']=args==[expected['boot_args']]
    result['properties_match']={k:roots.get(k)==v for k,v in expected['properties'].items()}
    result['qualification_checks_pass']=bool(result['channel_qualified'] and all(v==0 for v in statuses.values()) and
        all(result['module_uuid_checks'].values()) and result['withdrawn_observer_absent'] and
        result['kernel_uuid_matches'] and result['boot_args_match'] and all(result['properties_match'].values()))
    try: fw_check=qualify(fw,plistlib.loads(acc))
    except Exception as exc: fw_check={'qualified':False,'error':str(exc)}
    result['actual_fw_control']=fw_check
    result['qualification_checks_pass']=bool(result['qualification_checks_pass'] and fw_check['qualified'])
    result['daily_function_confirmation_required']=True
    result['sleep_authorized']=False
    (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'out':str(out),'boot_uuid':boot_uuid,'qualification_checks_pass':result['qualification_checks_pass'],'raw_b0_b7':result['raw_b0_b7'],'sleep_authorized':False},ensure_ascii=False,indent=2))

if __name__=='__main__': main()
