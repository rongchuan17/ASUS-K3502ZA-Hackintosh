"""Copy the reviewed rollback config to the USB, then invoke the reviewed installer.
Default is the installer's read-only precheck. Requires --apply for physical writes.
"""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse
import hashlib
import json
import os
import subprocess

root=Path(__file__).resolve().parent
parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
env=os.environ.copy();env['PYTHONDONTWRITEBYTECODE']='1'
subprocess.run(['python3',str(root/'install_candidate.py')],env=env,check=True)
if not args.apply:raise SystemExit(0)
m=json.loads((root/'candidate-manifest.json').read_text());case=json.loads((root/'case.json').read_text())
original=(Path(m['package'])/'rollback-config.plist').read_bytes()
if hashlib.sha256(original).hexdigest()!=m['baseline_config_sha256']:raise SystemExit('rollback hash mismatch')
rescue=Path('/Volumes/OC')/('ASUS-KJ-'+case['case_uuid'].replace('-','')[:12]+'-rollback-config.plist')
if rescue.exists():raise SystemExit('rescue path exists; preserve and review before continuing')
authorization={'captured_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'user_reply':'ok',
               'case_uuid':case['case_uuid'],'scope':'Install exact reviewed kernel writer/config/reader; save its reviewed rollback config on UMaster; after the first user-manual ordinary boot verify and save descriptor, restore disk baseline config, then second user-manual ordinary restart to reader. Zero sleep; no automatic power actions.',
               'candidate_config_sha256':m['candidate_config_sha256'],'baseline_config_sha256':m['baseline_config_sha256'],
               'rescue_path':str(rescue),'power_actions':[]}
(root/'checks/authorization.json').write_text(json.dumps(authorization,ensure_ascii=False,indent=2)+'\n')
with rescue.open('xb') as f:f.write(original);f.flush();os.fsync(f.fileno())
if rescue.read_bytes()!=original:raise SystemExit('rescue readback mismatch')
(root/'checks/usb-rescue-copy.json').write_text(json.dumps({'path':str(rescue),'sha256':hashlib.sha256(original).hexdigest(),'verified':True,'existing_files_replaced':[]},indent=2)+'\n')
subprocess.run(['python3',str(root/'install_candidate.py'),'--apply'],env=env,check=True)
record=Path((root/'latest-installation.txt').read_text().strip());result=json.loads(record.read_text())
result['authorization']=authorization;result['usb_rescue_config']={'path':str(rescue),'sha256':hashlib.sha256(original).hexdigest(),'verified':True}
record.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'installation_complete':True,'rescue_config':str(rescue),'record':str(record),'power_actions':[]},ensure_ascii=False))
