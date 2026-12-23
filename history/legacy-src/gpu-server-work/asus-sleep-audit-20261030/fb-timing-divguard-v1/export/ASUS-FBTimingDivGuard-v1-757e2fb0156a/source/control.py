"""Exact-case UMaster operations. No power actions; default is read-only precheck."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse,json,os,plistlib,struct,subprocess
from host_common import command,digest,files,verify_volume
ROOT=Path(__file__).resolve().parent;V=Path('/Volumes/OC');GUID='7C436110-AB2A-4BBB-A880-FE41995C9F82'

def require(ok,why):
    if not ok:raise ValueError(why)
def save(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
def stamp():return datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S')
def context():
    m=json.loads((ROOT/'candidate-manifest.json').read_text());p=Path(m['package']);b=json.loads((ROOT/'checks/baseline.json').read_text())['efi_manifest']
    ng='OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'
    require(m['changed_files']=={ng:m['candidate_ng_sha256'],'OC/config.plist':m['candidate_config_sha256']},'write scope mismatch')
    require(m['package_target_sources']=={'OC/config.plist':'candidate-config.plist',ng:'NootedGreen.kext/Contents/MacOS/NootedGreen'},'source scope mismatch')
    require(m['rescue_directory']=='ASUS-FT1-'+m['case_uuid'].replace('-','')[:12],'rescue scope mismatch')
    actual=files(p);actual.pop('candidate-manifest.json',None);require(actual==m['package_files'],'package drift')
    require(digest(ROOT/'control.py')==m['package_files']['source/control.py'] and digest(ROOT/'host_common.py')==m['package_files']['source/host_common.py'],'operator source drift')
    require(files(ROOT/'backup/EFI')==b,'backup drift');verify_volume(m['partition_uuid'])
    return m,p,b
def expected(m,b):
    out=dict(b);out.update(m['changed_files']);return out
def authorize(m,key):
    a=json.loads((ROOT/'authorization.json').read_text());require(a['case_uuid']==m['case_uuid'] and a['candidate_config_sha256']==m['candidate_config_sha256'] and a['candidate_ng_sha256']==m['candidate_ng_sha256'] and a.get(key) is True,'missing exact authorization')
def atomic(path,data,m):
    temp=path.with_name('.ASUS-FT1-'+m['case_uuid'].replace('-','')[:12]+'.tmp');created=False
    try:
        with temp.open('xb') as f:created=True;f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        if created and temp.exists():temp.unlink()
def observe(m,p,candidate):
    boot=command(['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).strip();require(command(['/usr/sbin/sysctl','-n','kern.uuid']).strip()==m['kernel_uuid'],'kernel changed')
    loaded=command(['/usr/bin/kmutil','showloaded','--list-only'])
    for bid,uid in [('com.StezzaPilot.NootedGreen',m['candidate_ng_uuid'] if candidate else m['baseline_ng_uuid']),('as.vit9696.Lilu',m['lilu_uuid']),('com.apple.driver.AppleRTC',m['rtc_uuid']),('com.xxxxx.driver.AppleIntelTGLGraphicsFramebuffer',m['fb_uuid'])]:
        rows=[x for x in loaded.splitlines() if bid in x];require(len(rows)==1 and uid in rows[0],'loaded identity mismatch: '+bid)
    require(not any(x in loaded for x in ('org.asus.sleep.RTCTraceCheck','org.asus.sleep.RTCAlarmCheck','org.asus.sleep.StageJournal','org.asus.sleep.JournalWrite')),'old diagnostic loaded')
    config=plistlib.loads((p/('candidate-config.plist' if candidate else 'rollback-config.plist')).read_bytes());args=config['NVRAM']['Add'][GUID]['boot-args'].strip();require(command(['/usr/sbin/sysctl','-n','kern.bootargs']).strip()==args,'runtime args mismatch')
    props=command(['/usr/sbin/ioreg','-l','-w0']);fixes={'asus-bcs-build':'"v9-bcs-legacy-optin"','asus-bcs-legacy-route':'Yes','asus-sleepdiag-nvramfix-state':'"applied"','asus-d13tc2-state':'"applied-21-sites"','asus-ui-timeout-installed':'Yes','asus-ui-timeout-build':'"ui-timeout-v1-on-v9"'}
    require(all('"'+k+'" = '+v in props for k,v in fixes.items()),'original fix marker mismatch')
    result={'boot_uuid':boot,'loaded':loaded,'runtime_args':args,'original_six_fixes_match':True}
    if candidate:
        raw=subprocess.run(['/usr/sbin/sysctl','-b','debug.ngreen_asus_timing_guard'],capture_output=True,check=True).stdout;status=struct.unpack('<8I',raw)
        require(status==(1,32,1,1,1,1,0,0),'actual live guard/UUID/unwind check failed')
        require('"asus-fbtiming-divguard-state" = "applied"' in props and '"asus-fbtiming-divguard-build" = "fbtiming-divguard-v1"' in props,'guard marker mismatch');result['status']=list(status)
    return result
def restore(m,p,b):
    current=files(V/'EFI');target=expected(m,b)
    require(current.keys()==b.keys(),'unreviewed EFI paths')
    require(all(value in (b[k],target[k]) for k,value in current.items()),'unknown file contents; refuse overwrite')
    for relative in ['OC/config.plist',*[k for k in m['changed_files'] if k!='OC/config.plist']]:
        if current[relative]!=b[relative]:atomic(V/'EFI'/relative,(ROOT/'backup/EFI'/relative).read_bytes(),m)
    require(files(V/'EFI')==b,'restoration mismatch')
def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['precheck','install','qualify','restore'],nargs='?',default='precheck');parser.add_argument('--apply',action='store_true');parser.add_argument('--functions-confirmed',action='store_true');a=parser.parse_args();m,p,b=context();current=files(V/'EFI')
    if a.action=='restore':
        require(current.keys()==b.keys() and all(v in (b[k],expected(m,b)[k]) for k,v in current.items()),'unknown EFI content')
        if not a.apply:print(json.dumps({'restore_available':True,'changed_files':[k for k in current if current[k]!=b[k]],'power_actions':[]}));return
        authorize(m,'rollback_authorized');restore(m,p,b);out=ROOT/('restore-'+stamp());out.mkdir();save(out/'receipt.json',{'case_uuid':m['case_uuid'],'baseline_disk_restored':True,'running_guard_unchanged_until_next_user_boot':True,'power_actions':[]});print(json.dumps({'baseline_disk_restored':True,'running_guard_unchanged_until_next_user_boot':True,'power_actions':[]}));return
    if a.action=='qualify':
        require(current==expected(m,b),'candidate disk drift');r=observe(m,p,True);install=Path((ROOT/'latest-installation.txt').read_text().strip());old=json.loads((install/'receipt.json').read_text());require(r['boot_uuid']!=old['boot_uuid'],'new user ordinary boot not observed')
        require(files(V/m['rescue_directory'])=={k:b[k] for k in m['changed_files']},'rescue drift')
        out=ROOT/('qualification-'+stamp());out.mkdir();r.update({'case_uuid':m['case_uuid'],'functions_confirmed':a.functions_confirmed,'startup_code_qualified':True,'sleep_wake_qualified':False,'candidate_retained_on_disk':True,'power_actions':[]});save(out/'receipt.json',r);(ROOT/'latest-qualification.txt').write_text(str(out)+'\n');print(json.dumps({'startup_code_qualified':True,'functions_confirmed':a.functions_confirmed,'boot_uuid':r['boot_uuid'],'status':r['status'],'result':str(out/'receipt.json'),'sleep_authorized':False,'power_actions':[]}));return
    require(current==b,'preinstall EFI drift');require(not (V/m['rescue_directory']).exists(),'rescue target exists');r=observe(m,p,False);result={'case_uuid':m['case_uuid'],'boot_uuid':r['boot_uuid'],'files_before':len(b),'candidate_config_sha256':m['candidate_config_sha256'],'candidate_ng_sha256':m['candidate_ng_sha256'],'applied':False,'power_actions':[],'physical_writes':[]};save(ROOT/'checks/install-precheck.json',result)
    if a.action=='precheck' or not a.apply:print(json.dumps(result));return
    authorize(m,'install_authorized');authorize(m,'rollback_authorized');out=ROOT/('install-'+stamp());out.mkdir();save(out/'before.json',b);save(out/'runtime-before.json',r);rescue=V/m['rescue_directory'];rescue.mkdir()
    for relative in m['changed_files']:
        target=rescue/relative;target.parent.mkdir(parents=True,exist_ok=True)
        with target.open('xb') as f:f.write((ROOT/'backup/EFI'/relative).read_bytes());f.flush();os.fsync(f.fileno())
    require(files(rescue)=={k:b[k] for k in m['changed_files']},'rescue readback failed')
    try:
        for relative in [*[k for k in m['changed_files'] if k!='OC/config.plist'],'OC/config.plist']:
            atomic(V/'EFI'/relative,(p/m['package_target_sources'][relative]).read_bytes(),m)
        require(files(V/'EFI')==expected(m,b),'installation readback failed');command(['/usr/bin/codesign','--verify','--strict',str(V/'EFI/OC/Kexts/NootedGreen.kext')])
    except Exception:
        restore(m,p,b);raise
    result.update({'applied':True,'installation_dir':str(out),'rescue_directory':str(rescue),'physical_writes':list(m['changed_files']),'rescue_file_paths':list(m['changed_files']),'all_other_efi_files_unchanged':True});save(out/'receipt.json',result);save(out/'after.json',files(V/'EFI'));(ROOT/'latest-installation.txt').write_text(str(out)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
