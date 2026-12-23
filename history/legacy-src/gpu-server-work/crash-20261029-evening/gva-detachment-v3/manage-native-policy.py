#!/usr/bin/env python3
"""安装/恢复ASUS图形适配层中的本机会话策略；不结束桌面、不重启。"""
from pathlib import Path
import os,sys,json,hashlib,subprocess,shutil,time
HERE=Path(__file__).resolve().parent
TARGET=Path('/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle')
FLAG=Path('/Library/GPUBundles/asus-gva-native-v3.enabled')
PRIOR_FLAG=Path('/Library/GPUBundles/asus-gva-native-v2.enabled')
STATE=HERE/'policy-installation.json'
def manifest(root):return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file()}
def protected(plan):
 for name,expected in plan['protected'].items():assert manifest(Path(name))==expected,'受保护组件变化：'+name
def copy(src,dst):
 dst.mkdir()
 for p in sorted(src.rglob('*')):
  assert not p.is_symlink();d=dst/p.relative_to(src)
  if p.is_dir():d.mkdir(exist_ok=True)
  else:shutil.copyfile(p,d);d.chmod(0o755 if 'MacOS' in p.parts else 0o644)
 assert manifest(src)==manifest(dst)
def main():
 assert os.geteuid()==0,'需要本机管理员验证'
 assert sys.argv[1:] in [['--install'],['--restore']]
 plan=json.loads((HERE/'policy-plan.json').read_text());assert plan['target']==str(TARGET) and plan['flag']==str(FLAG)
 assert not TARGET.is_symlink() and not FLAG.is_symlink() and not PRIOR_FLAG.is_symlink()
 restore=sys.argv[1]=='--restore';protected(plan)
 if restore:
  assert json.loads(STATE.read_text())['state']=='installed-awaiting-reboot'
  assert manifest(TARGET)==plan['after'];source=Path(plan['safe_restore_source']);expected=plan['safe_restore_manifest']
  if FLAG.exists():assert FLAG.read_text()==plan['flag_contents']
 else:
  assert not STATE.exists() and not FLAG.exists();assert PRIOR_FLAG.read_text()==plan['prior_flag_contents'];assert manifest(TARGET)==plan['before'];source=Path(plan['candidate']);expected=plan['after']
 assert manifest(source)==expected
 token=str(time.time_ns());stage=TARGET.with_name('.asus-gva-stage-'+token+'.bundle');keep=TARGET.with_name('.asus-gva-previous-'+token+'.bundle');flag_before=FLAG.read_bytes() if FLAG.exists() else None;prior_before=PRIOR_FLAG.read_bytes() if PRIOR_FLAG.exists() else None
 copy(source,stage)
 try:
  subprocess.run(['/usr/bin/codesign','--verify','--deep','--strict',str(stage)],check=True)
  TARGET.rename(keep)
  try:
   stage.rename(TARGET);assert manifest(TARGET)==expected;protected(plan)
   if restore:
    if FLAG.exists():FLAG.unlink()
    if PRIOR_FLAG.exists():
     assert PRIOR_FLAG.read_text()==plan['prior_flag_contents'];PRIOR_FLAG.unlink()
   else:
    with FLAG.open('x') as f:f.write(plan['flag_contents'])
    FLAG.chmod(0o644)
    PRIOR_FLAG.unlink()
   d={'state':'restored' if restore else 'installed-awaiting-reboot','time':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'previous_bundle':str(keep),'target':str(TARGET),'flag':str(FLAG),'efi_unchanged':True,'extensions_unchanged':True,'va_unchanged':True,'main_metal_text_unchanged':True,'visual_result_verified':False,'reboot_performed':False}
   STATE.write_text(json.dumps(d,ensure_ascii=False,indent=2));owner=HERE.stat();os.chown(STATE,owner.st_uid,owner.st_gid)
  except BaseException:
   if TARGET.exists():shutil.rmtree(TARGET)
   keep.rename(TARGET)
   if flag_before is None:
    if FLAG.exists():FLAG.unlink()
   else:FLAG.write_bytes(flag_before)
   if prior_before is None:
    if PRIOR_FLAG.exists():PRIOR_FLAG.unlink()
   else:PRIOR_FLAG.write_bytes(prior_before)
   raise
 finally:
  if stage.exists():shutil.rmtree(stage)
 if restore and Path('/usr/bin/notifyutil').exists():
  for name in ['local.asus.gva.policy.restore.v3','local.asus.gva.policy.restore.v2']:subprocess.run(['/usr/bin/notifyutil','-p',name],check=True)
 print('恢复完成；已请求当前会话恢复原策略。' if restore else '适配层候选已安装，其他组件校验一致。未重启、未测试视频。')
if __name__=='__main__':main()
