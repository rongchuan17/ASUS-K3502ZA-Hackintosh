"""Install this exact candidate only after approval. Default: read-only precheck."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse
import hashlib
import json
import os
from collect_writer import verify_volume,files,digest

ROOT=Path(__file__).resolve().parent
parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
m=json.loads((ROOT/'candidate-manifest.json').read_text());case=json.loads((ROOT/'case.json').read_text())
package=Path(m['package']);volume=Path('/Volumes/OC');efi=volume/'EFI'
device=verify_volume(m['partition_uuid'])
baseline=json.loads((ROOT/'checks/baseline.json').read_text())
if files(efi)!=baseline['efi_manifest'] or files(Path(baseline['local_backup']))!=baseline['efi_manifest']:
    raise SystemExit('baseline/source/backup drift')
for relative,expected in m['package_files'].items():
    p=package/relative
    if p.is_symlink() or digest(p)!=expected:raise SystemExit('candidate package mismatch: '+relative)
if set(files(package))!=set(m['package_files'])|{'candidate-manifest.json'}:raise SystemExit('unexpected package contents')
if json.loads((package/'candidate-manifest.json').read_text())!=m:raise SystemExit('package metadata mismatch')
target_kext=efi/'OC/Kexts/ASUSJournalWrite.kext';target_tools=volume/m['usb_tools_directory']
if target_kext.exists() or target_tools.exists():raise SystemExit('new target exists; preserve and stop')
if any((volume/n).exists() for n in (case['seed_file'],case['read_file'])):raise SystemExit('case output exists')
record={'timestamp_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'case_uuid':case['case_uuid'],
        'partition_uuid':m['partition_uuid'],'bsd_device':device,'precheck_passed':True,'applied':False,
        'baseline_manifest':baseline['efi_manifest'],'power_actions':[]}
if not args.apply:
    (ROOT/'checks/install-precheck.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({'precheck_passed':True,'existing_files_to_replace':['OC/config.plist'],
                      'new_kext_files':len(m['new_kext_files']),'new_tools':m['usb_tools_directory'],'power_actions':[]}));raise SystemExit(0)
out=ROOT/('install-'+datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S'));out.mkdir()
(out/'precheck.json').write_text(json.dumps(record,indent=2)+'\n')
def copy_new_tree(source,target):
    target.mkdir()
    for p in sorted(source.rglob('*')):
        if p.is_file():
            dest=target/p.relative_to(source);dest.parent.mkdir(parents=True,exist_ok=True)
            with dest.open('xb') as f:f.write(p.read_bytes());f.flush();os.fsync(f.fileno())
try:
    copy_new_tree(package/'ASUSJournalWrite.kext',target_kext)
    copy_new_tree(package/'usb-tools',target_tools)
    if files(target_kext)!=files(package/'ASUSJournalWrite.kext') or files(target_tools)!=files(package/'usb-tools'):
        raise RuntimeError('copy verification failed before config activation')
    cfg=efi/'OC/config.plist';temporary=cfg.parent/('.ASUS-KJ-'+case['case_uuid']+'.install')
    with temporary.open('xb') as f:f.write((package/'candidate-config.plist').read_bytes());f.flush();os.fsync(f.fileno())
    os.replace(temporary,cfg)
    expected=dict(baseline['efi_manifest']);expected['OC/config.plist']=m['candidate_config_sha256'];expected.update(m['new_kext_files'])
    if files(efi)!=expected:raise RuntimeError('EFI manifest changed unexpectedly')
    record.update({'applied':True,'existing_files_replaced':['OC/config.plist'],'new_kext_files':list(m['new_kext_files']),
                    'tools_directory':str(target_tools),'all_other_existing_efi_files_unchanged':True,
                    'candidate_config_sha256':digest(cfg),'hardware_qualified':False,
                    'rollback_config':str(ROOT/'backup/EFI/OC/config.plist')})
except Exception as error:
    record['error']=str(error);record['partial_paths_preserved']=[str(target_kext),str(target_tools)]
    (out/'installation.json').write_text(json.dumps(record,indent=2)+'\n');raise
(out/'installation.json').write_text(json.dumps(record,indent=2)+'\n');(ROOT/'latest-installation.txt').write_text(str(out/'installation.json')+'\n')
print(json.dumps({'applied':True,'record':str(out/'installation.json'),'power_actions':[]}))
