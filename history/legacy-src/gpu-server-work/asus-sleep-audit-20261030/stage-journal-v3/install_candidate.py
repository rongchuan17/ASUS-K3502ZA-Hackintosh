"""Exact reviewed candidate installation. Default is read-only; no power/arming commands."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse
import hashlib
import json
import os
from host_common import command,digest,files,verify_volume

ROOT=Path(__file__).resolve().parent;VOLUME=Path('/Volumes/OC')


def main():
    p=argparse.ArgumentParser();p.add_argument('--apply',action='store_true');args=p.parse_args()
    m=json.loads((ROOT/'candidate-manifest.json').read_text());case=json.loads((ROOT/'case.json').read_text());package=Path(m['package'])
    b=json.loads((ROOT/'checks/baseline.json').read_text());device=verify_volume(m['partition_uuid'])
    if files(VOLUME/'EFI')!=b['efi_manifest'] or files(ROOT/'backup/EFI')!=b['efi_manifest']:raise ValueError('baseline or backup drift')
    if files(package)!=dict(m['package_files'],**{'candidate-manifest.json':digest(ROOT/'candidate-manifest.json')}):raise ValueError('package content drift')
    if json.loads((package/'candidate-manifest.json').read_text())!=m:raise ValueError('package manifest mismatch')
    cfg=VOLUME/'EFI/OC/config.plist';kext=cfg.parent/'Kexts/ASUSStageJournal.kext';tools=VOLUME/m['usb_tools_directory'];rescue=VOLUME/m['rescue_config_file']
    if any(path.exists() for path in (kext,tools,rescue,VOLUME/case['input_file'],VOLUME/case['read_file'])):raise ValueError('new path/case exists; preserve and stop')
    if command(['/usr/sbin/sysctl','-n','kern.uuid']).strip()!=m['native_kernel_uuid']:raise ValueError('native kernel changed')
    loaded=command(['/usr/bin/kmutil','showloaded','--list-only'])
    for name,uid in [('com.StezzaPilot.NootedGreen',m['baseline_ng_uuid']),('as.vit9696.Lilu','38ACFA46-F60C-3795-B868-EF32F98C78ED')]:
        rows=[line for line in loaded.splitlines() if name in line]
        if len(rows)!=1 or uid not in rows[0]:raise ValueError('loaded baseline changed')
    for name in ('org.asus.sleep.StageJournal','org.asus.sleep.JournalWrite'):
        if name in loaded:raise ValueError('prior diagnostic writer unexpectedly loaded')
    record={'captured_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'case_uuid':case['case_uuid'],'bsd_device':device,
            'precheck_passed':True,'applied':False,'existing_files_to_replace':['OC/config.plist'],
            'new_kext_files':m['new_kext_files'],'new_usb_tools':str(tools),'rescue_config':str(rescue),
            'sleep_authorized':False,'arm_actions':[],'power_actions':[]}
    if not args.apply:
        (ROOT/'checks/install-precheck.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record));return
    out=ROOT/('install-'+datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S'));out.mkdir()
    (out/'before.json').write_text(json.dumps(b,indent=2)+'\n')
    original=(ROOT/'backup/EFI/OC/config.plist').read_bytes()
    def exclusive(path,data):
        with path.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        if path.read_bytes()!=data:raise ValueError('new file readback mismatch')
    def copy_tree(source,target):
        target.mkdir()
        for source_file in sorted(source.rglob('*')):
            if source_file.is_file():
                target_file=target/source_file.relative_to(source);target_file.parent.mkdir(parents=True,exist_ok=True);exclusive(target_file,source_file.read_bytes())
    try:
        exclusive(rescue,original)
        copy_tree(package/'ASUSStageJournal.kext',kext);copy_tree(package/'usb-tools',tools)
        if files(kext)!=files(package/'ASUSStageJournal.kext') or files(tools)!=files(package/'usb-tools'):raise ValueError('copy mismatch before activation')
        temp=cfg.parent/('.ASUS-SJ3-'+case['case_uuid']+'.install');exclusive(temp,(package/'candidate-config.plist').read_bytes());os.replace(temp,cfg)
        expected=dict(b['efi_manifest']);expected['OC/config.plist']=m['candidate_config_sha256'];expected.update(m['new_kext_files'])
        if files(VOLUME/'EFI')!=expected:raise ValueError('post-install EFI verification failed')
        record.update({'applied':True,'all_other_existing_files_unchanged':True,'candidate_config_sha256':digest(cfg),
                       'baseline_snapshot':str(ROOT/'backup/EFI'),'hardware_qualified':False})
    except Exception as error:
        record['error']=str(error)
        if cfg.exists() and digest(cfg)==m['candidate_config_sha256']:
            temp=cfg.parent/('.ASUS-SJ3-'+case['case_uuid']+'.failed-restore');exclusive(temp,original);os.replace(temp,cfg)
            record['candidate_config_rolled_back_after_failed_install']=digest(cfg)==m['baseline_config_sha256']
        (out/'installation.json').write_text(json.dumps(record,indent=2)+'\n');raise
    (out/'installation.json').write_text(json.dumps(record,indent=2)+'\n');(ROOT/'latest-installation.txt').write_text(str(out/'installation.json')+'\n')
    print(json.dumps({'installed':True,'record':str(out/'installation.json'),'arm_actions':[],'power_actions':[]}))


if __name__=='__main__':main()
