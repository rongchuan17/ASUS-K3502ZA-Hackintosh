"""Reviewed candidate operations. Default precheck is read-only; never performs power actions."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse,hashlib,json,os,plistlib,re,shutil,struct,subprocess
from host_common import command,digest,files,verify_volume

ROOT=Path(__file__).resolve().parent;V=Path('/Volumes/OC');GUID='7C436110-AB2A-4BBB-A880-FE41995C9F82'
def require(ok,message):
    if not ok:raise ValueError(message)
def save(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
def stamp():return datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S')
def atomic_config(data):
    target=V/'EFI/OC/config.plist';temp=target.with_name('.ASUS-RTCTraceControl-config.tmp');created=False
    try:
        with temp.open('xb') as f:created=True;f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(temp,target)
    finally:
        if created and temp.exists():temp.unlink()
def authorize(manifest,key):
    auth=json.loads((ROOT/'authorization.json').read_text())
    require(auth['case_uuid']==manifest['case_uuid'] and auth['candidate_config_sha256']==manifest['candidate_config_sha256'] and auth.get(key) is True,'missing exact current authorization')
def load_context():
    m=json.loads((ROOT/'candidate-manifest.json').read_text());b=json.loads((ROOT/'checks/baseline.json').read_text());package=Path(m['package'])
    actual=files(package);actual.pop('candidate-manifest.json',None);require(actual==m['package_files'],'package drift')
    require(digest(ROOT/'control.py')==m['package_files']['source/control.py'] and digest(ROOT/'host_common.py')==m['package_files']['source/host_common.py'],'local operator source drift')
    require(files(ROOT/'backup/EFI')==b['efi_manifest'],'backup drift');verify_volume(m['partition_uuid'])
    require(digest(package/'rollback-config.plist')==m['baseline_config_sha256'],'rollback hash drift')
    return m,b,package
def expected_efi(m,b,candidate):
    expected=dict(b['efi_manifest']);expected.update(m['new_kext_files'])
    if candidate:expected['OC/config.plist']=m['candidate_config_sha256']
    return expected
def baseline_runtime(m,package):
    boot=command(['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).strip();require(command(['/usr/sbin/sysctl','-n','kern.uuid']).strip()==m['native_kernel_uuid'],'kernel changed')
    loaded=command(['/usr/bin/kmutil','showloaded','--list-only'])
    for bundle,uid in [('com.StezzaPilot.NootedGreen',m['baseline_ng_uuid']),('as.vit9696.Lilu',m['baseline_lilu_uuid']),('com.apple.driver.AppleRTC',m['native_rtc_uuid'])]:
        rows=[line for line in loaded.splitlines() if bundle in line];require(len(rows)==1 and uid in rows[0],'preinstall loaded identity mismatch: '+bundle)
    require(not any(name in loaded for name in ('org.asus.sleep.RTCTraceCheck','org.asus.sleep.StageJournal','org.asus.sleep.JournalWrite','org.asus.sleep.RTCAlarmCheck')),'diagnostic already loaded')
    original=plistlib.loads((package/'rollback-config.plist').read_bytes());require(command(['/usr/sbin/sysctl','-n','kern.bootargs']).strip()==original['NVRAM']['Add'][GUID]['boot-args'].strip(),'preinstall runtime args changed')
    properties=command(['/usr/sbin/ioreg','-l','-w0']);fixes={'asus-bcs-build':'"v9-bcs-legacy-optin"','asus-bcs-legacy-route':'Yes','asus-sleepdiag-nvramfix-state':'"applied"','asus-d13tc2-state':'"applied-21-sites"','asus-ui-timeout-installed':'Yes','asus-ui-timeout-build':'"ui-timeout-v1-on-v9"'}
    require(all(f'"{key}" = {value}' in properties for key,value in fixes.items()),'preinstall repair marker changed');return boot
def runtime(m,package):
    boot=command(['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).strip();require(command(['/usr/sbin/sysctl','-n','kern.uuid']).strip()==m['native_kernel_uuid'],'kernel changed')
    loaded=command(['/usr/bin/kmutil','showloaded','--list-only'])
    for bundle,uid in [('org.asus.sleep.RTCTraceCheck',m['module_uuid']),('com.StezzaPilot.NootedGreen',m['baseline_ng_uuid']),('as.vit9696.Lilu',m['baseline_lilu_uuid']),('com.apple.driver.AppleRTC',m['native_rtc_uuid'])]:
        rows=[line for line in loaded.splitlines() if bundle in line];require(len(rows)==1 and uid in rows[0],'loaded identity mismatch: '+bundle)
    require(all(x not in loaded for x in ('org.asus.sleep.StageJournal','org.asus.sleep.JournalWrite','org.asus.sleep.RTCAlarmCheck')),'old diagnostic loaded')
    raw=subprocess.run(['/usr/sbin/sysctl','-b','debug.asus_rtc_trace_status'],capture_output=True,check=True).stdout
    require(len(raw)==32 and struct.unpack('<8I',raw)==(1,32,1,1,1,15,0,0),'live patch/protection/UUID gate failed')
    reg=command(['/usr/sbin/ioreg','-r','-c','ASUSRTCTraceCheck','-l','-w0'])
    for key,value in [('CaseUUID',m['case_uuid']),('BootUUID',boot),('Build','rtc-trace-control-readonly-v1')]:
        values=re.findall(r'"'+key+r'" = "([^"]*)"',reg);require(values==[value],'service '+key+' mismatch')
    candidate=plistlib.loads((package/'candidate-config.plist').read_bytes());args=candidate['NVRAM']['Add'][GUID]['boot-args'].strip()
    require(command(['/usr/sbin/sysctl','-n','kern.bootargs']).strip()==args,'runtime args changed')
    properties=command(['/usr/sbin/ioreg','-l','-w0']);fixes={'asus-bcs-build':'"v9-bcs-legacy-optin"','asus-bcs-legacy-route':'Yes','asus-sleepdiag-nvramfix-state':'"applied"','asus-d13tc2-state':'"applied-21-sites"','asus-ui-timeout-installed':'Yes','asus-ui-timeout-build':'"ui-timeout-v1-on-v9"'}
    require(all(f'"{key}" = {value}' in properties for key,value in fixes.items()),'repair marker changed')
    return {'boot_uuid':boot,'status':list(struct.unpack('<8I',raw)),'loaded':loaded,'registry':reg,'runtime_args':args,'repair_markers_match':True}
def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',nargs='?',choices=['precheck','install','qualify','preflight','restore'],default='precheck');parser.add_argument('--apply',action='store_true');parser.add_argument('--functions-confirmed',action='store_true');args=parser.parse_args()
    m,b,package=load_context();cfg=V/'EFI/OC/config.plist';current=files(V/'EFI');original=(package/'rollback-config.plist').read_bytes();candidate=(package/'candidate-config.plist').read_bytes()
    if args.action in ('precheck','install'):
        require(current==b['efi_manifest'],'preinstall EFI drift');require(not (V/'EFI/OC/Kexts/ASUSRTCTraceCheck.kext').exists() and not (V/m['rescue_config_file']).exists(),'new install targets already exist')
        boot=baseline_runtime(m,package)
        result={'case_uuid':m['case_uuid'],'boot_uuid':boot,'candidate_config_sha256':m['candidate_config_sha256'],'preinstall_files':len(current),'power_actions':[],'physical_writes':[],'applied':False};save(ROOT/'checks/install-precheck.json',result)
        if args.action=='precheck' or not args.apply:print(json.dumps(result));return
        authorize(m,'install_authorized');out=ROOT/('install-'+stamp());out.mkdir();save(out/'before.json',current)
        try:
            with (V/m['rescue_config_file']).open('xb') as f:f.write(original);f.flush();os.fsync(f.fileno())
            require((V/m['rescue_config_file']).read_bytes()==original,'rescue readback failed')
            target=V/'EFI/OC/Kexts/ASUSRTCTraceCheck.kext';shutil.copytree(package/'ASUSRTCTraceCheck.kext',target,copy_function=shutil.copyfile)
            for file in target.rglob('*'):
                if file.is_file():
                    with file.open('rb') as f:os.fsync(f.fileno())
            require(files(V/'EFI')==expected_efi(m,b,False),'new kext copy verification failed')
            command(['codesign','--verify','--strict',str(target)]);atomic_config(candidate)
            require(files(V/'EFI')==expected_efi(m,b,True),'installed manifest mismatch')
        except Exception:
            if cfg.exists() and digest(cfg)==m['candidate_config_sha256']:atomic_config(original)
            raise
        result.update({'applied':True,'installation_dir':str(out),'rescue_config':str(V/m['rescue_config_file']),'physical_writes':['new read-only inspector kext','root rescue config','OC/config.plist'],'other_existing_efi_unchanged':True});save(out/'receipt.json',result);(ROOT/'latest-installation.txt').write_text(str(out)+'\n');print(json.dumps(result));return
    if args.action=='restore':
        require(digest(cfg) in (m['candidate_config_sha256'],m['baseline_config_sha256']),'unknown config; refuse overwrite')
        existing=dict(current);existing['OC/config.plist']=m['baseline_config_sha256']
        require(all(existing.get(key)==value for key,value in b['efi_manifest'].items()),'existing baseline file changed')
        require(all(key in b['efi_manifest'] or m['new_kext_files'].get(key)==value for key,value in existing.items()),'unreviewed EFI file')
        if not args.apply:print(json.dumps({'restore_available':True,'current_config_sha256':digest(cfg),'power_actions':[]}));return
        authorize(m,'config_restore_authorized');atomic_config(original);require(digest(cfg)==m['baseline_config_sha256'],'restore failed');print(json.dumps({'disk_config_restored':True,'running_RTC_unchanged_until_restart':True,'power_actions':[]}));return
    if args.action=='qualify':
        require(current==expected_efi(m,b,True),'qualification EFI drift');install=Path((ROOT/'latest-installation.txt').read_text().strip());installed=json.loads((install/'receipt.json').read_text());r=runtime(m,package);require(r['boot_uuid']!=installed['boot_uuid'],'ordinary restart not observed');require(digest(V/m['rescue_config_file'])==m['baseline_config_sha256'],'rescue drift')
        save(ROOT/'checks/startup-precheck.json',r)
        if not args.apply:print(json.dumps({'startup_gates_passed':True,'boot_uuid':r['boot_uuid'],'status':r['status'],'disk_config_still_candidate':True,'power_actions':[]}));return
        require(args.functions_confirmed,'current user route/function confirmation required');authorize(m,'config_restore_authorized');out=ROOT/('qualification-'+stamp());out.mkdir();save(out/'runtime.json',r);(out/'candidate-config-before.plist').write_bytes(cfg.read_bytes());atomic_config(original);require(files(V/'EFI')==expected_efi(m,b,False),'restored EFI mismatch');r.update({'case_uuid':m['case_uuid'],'functions_confirmed':True,'disk_config_restored':True,'live_RTC_control_still_active':True,'power_actions':[]});save(out/'receipt.json',r);(ROOT/'latest-qualification.txt').write_text(str(out)+'\n');print(json.dumps({'startup_qualified':True,'boot_uuid':r['boot_uuid'],'baseline_disk_restored':True,'live_control_active':True,'result':str(out/'receipt.json'),'power_actions':[]}));return
    require(current==expected_efi(m,b,False),'preflight baseline EFI drift');q=Path((ROOT/'latest-qualification.txt').read_text().strip());receipt=json.loads((q/'receipt.json').read_text());r=runtime(m,package);require(r['boot_uuid']==receipt['boot_uuid'] and receipt['functions_confirmed'],'qualified boot changed');save(q/('preflight-'+stamp()+'.json'),r);print(json.dumps({'live_control_qualified':True,'boot_uuid':r['boot_uuid'],'status':r['status'],'sleep_requires_case_authorization':True,'power_actions':[]}))
if __name__=='__main__':main()
