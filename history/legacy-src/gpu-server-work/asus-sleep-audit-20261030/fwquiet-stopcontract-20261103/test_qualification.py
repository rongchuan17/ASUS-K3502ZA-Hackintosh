"""Replay only the actual read-only runtime decoder; never queries a machine."""
from pathlib import Path
import copy,hashlib,json,plistlib,runpy,struct,types
ROOT=Path(__file__).resolve().parent
ns=runpy.run_path(str(ROOT/'control.py'));runtime=ns['runtime'];env=runtime.__globals__
manifest=json.loads((ROOT/'candidate-manifest.json').read_text())
root={**manifest['original_markers'],'asus-direct-lrca-build':'direct-cpu-bar2-v1-review','asus-direct-lrca-profile':True,'asus-stop-contract-state':'validated-callers','asus-stop-contract-build':'native-stop-contract-v1'}
direct=[2,64,1,1,1,0,1,28,24,12,24,3,0,0,0,25]
closed=[1,80,1,1,3,0,1,0,1000000000,61000000000,550,550,550,0]
config=plistlib.loads((ROOT/'review-package/candidate/OC/config.plist').read_bytes())
args=config['NVRAM']['Add'][ns['GUID']]['boot-args'].strip()
required={**manifest['native_images'],'com.StezzaPilot.NootedGreen':manifest['candidate_ng_uuid']}
env['time']=types.SimpleNamespace(sleep=lambda seconds:None)

def replay(first=None,second=None,stats='Sleep Count:0\n',bad_image=False,short=False,stop_disabled=False,stop_error=False,stop_short=False):
    samples=[closed[:] if first is None else first,closed[:] if second is None else second]
    seen=0
    def fake(argv):
        nonlocal seen
        if argv==['/usr/sbin/sysctl','-n','kern.bootsessionuuid']:return b'FIXTURE-BOOT\n'
        if argv==['/usr/sbin/sysctl','-n','kern.uuid']:return manifest['kernel_uuid'].encode()
        if argv==['/usr/bin/kmutil','showloaded','--list-only']:
            return '\n'.join(bid+' (1) '+('wrong' if bad_image and bid=='com.StezzaPilot.NootedGreen' else uid) for bid,uid in required.items()).encode()
        if argv==['/usr/sbin/sysctl','-n','kern.bootargs']:return args.encode()
        if argv==['/usr/sbin/ioreg','-a','-l','-p','IOService','-d','1']:return plistlib.dumps(root)
        if argv==['/usr/sbin/sysctl','-b','debug.ngreen_asus_timing_guard']:return struct.pack('<8I',*manifest['timing_guard'])
        if argv==['/usr/sbin/ioreg','-a','-l','-r','-c','AsusK35FanControl']:return plistlib.dumps([{'IOObjectClass':'AsusK35FanControl','State':{'LeaseActive':False,'RecoveryRequired':False}}])
        if argv==['/usr/sbin/sysctl','-b','debug.ngreen_asus_direct_lrca']:return struct.pack('<16I',*direct)
        if argv==['/usr/sbin/sysctl','-b','debug.ngreen_asus_fw_awake']:
            value=struct.pack('<8I6Q',*samples[min(seen,1)]);seen+=1;return value[:-1] if short else value
        if argv==['/usr/sbin/sysctl','-b','debug.ngreen_asus_stop_contract']:
            status=[1,96,1,1,0 if stop_disabled else 1,1 if stop_error else 0,0,0,0,0,0,0,0,0,0,0]
            value=struct.pack('<8I8Q',*status)
            return value[:-1] if stop_short else value
        if argv==['/usr/bin/pmset','-g','stats']:return stats.encode()
        raise AssertionError(argv)
    env['run']=fake
    return runtime(manifest,True)

cases=[]
r=replay();assert r['all_passed'] and not r['conditional_direct_repair_exercised'];cases.append('closed/frozen and conditional repair0 correctly separate')
a=closed[:];a[4]=2;r=replay(first=a);assert not r['all_passed'] and not r['checks']['watchdog_closed'];cases.append('first sample still closing rejected')
a=closed[:];a[10]=a[11]=551;r=replay(second=a);assert not r['all_passed'] and not r['checks']['watchdog_frozen'];cases.append('new callback/completion after first sample rejected')
r=replay(stats='Sleep Count:1\n');assert not r['all_passed'] and not r['checks']['no_full_sleep_yet'];cases.append('sleep before qualification rejected')
a=closed[:];a[5]=1;r=replay(second=a);assert not r['all_passed'];cases.append('ownership error rejected')
try:replay(short=True)
except RuntimeError:cases.append('short telemetry rejected')
else:raise AssertionError('short telemetry accepted')
r=replay(bad_image=True);assert not r['all_passed'] and not r['checks']['images'];cases.append('wrong loaded module rejected')
r=replay();assert r['all_passed'] and not r['shutdown_branch_observed'];cases.append('enabled shutdown guard with zero branch counts qualified only for startup')
r=replay(stop_disabled=True);assert not r['all_passed'] and not r['checks']['stop_contract_enabled'];cases.append('disabled stop guard rejected')
r=replay(stop_error=True);assert not r['all_passed'];cases.append('stop profile or route error rejected')
try:replay(stop_short=True)
except RuntimeError:cases.append('short stop telemetry rejected')
else:raise AssertionError('short stop telemetry accepted')
result={'cases':cases,'all_passed':True,'controller_sha256':hashlib.sha256((ROOT/'control.py').read_bytes()).hexdigest(),'machine_queries':[],'EFI_writes':[]}
(ROOT/'qualification-parser-tests.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({'cases':len(cases),'all_passed':True}))
