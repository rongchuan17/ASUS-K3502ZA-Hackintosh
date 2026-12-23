#!/usr/bin/env python3
"""仅安装或回退视频缩放能力绕过，不改EFI，不重启，不启动视频测试。"""
from pathlib import Path
import os,json,hashlib,shutil,subprocess,time,sys
HERE=Path(__file__).resolve().parent
TARGET=Path('/Library/GPUBundles/AppleIntelTGLGraphicsVADriver.bundle')
STATE=HERE/'scaler-installation.json'
def manifest(root):return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file()}
def protected(plan):
 for name,expected in plan['protected'].items():assert manifest(Path(name))==expected,'受保护组件发生变化：'+name
def copy_bytes(src,dst):
 dst.mkdir()
 for p in sorted(src.rglob('*')):
  assert not p.is_symlink(),'拒绝符号链接'
  d=dst/p.relative_to(src)
  if p.is_dir():d.mkdir(exist_ok=True)
  else:shutil.copyfile(p,d);d.chmod(0o755 if 'MacOS' in p.parts else 0o644)
 assert manifest(src)==manifest(dst)
def main():
 assert os.geteuid()==0,'需要本机管理员验证'
 assert sys.argv[1:] in [['--install'],['--restore']]
 plan=json.loads((HERE/'scaler-plan.json').read_text());assert plan['target']==str(TARGET)
 assert not TARGET.is_symlink()
 restore=sys.argv[1]=='--restore'
 protected(plan)
 if restore:
  record=json.loads(STATE.read_text());assert record['state']=='installed-awaiting-reboot'
  assert manifest(TARGET)==plan['after'];source=Path(plan['backup']);expected=plan['before']
 else:
  assert not STATE.exists(),'已有安装记录，停止重复安装'
  assert manifest(TARGET)==plan['before'];source=Path(plan['candidate']);expected=plan['after']
 assert manifest(source)==expected
 token=str(time.time_ns());stage=TARGET.with_name('.asus-scaler-stage-'+token+'.bundle');keep=TARGET.with_name('.asus-scaler-previous-'+token+'.bundle')
 copy_bytes(source,stage)
 try:
  subprocess.run(['/usr/bin/codesign','--verify','--deep','--strict',str(stage)],check=True)
  TARGET.rename(keep)
  try:
   stage.rename(TARGET);assert manifest(TARGET)==expected;protected(plan)
   state={'state':'restored-awaiting-reboot' if restore else 'installed-awaiting-reboot','time':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'previous_bundle':str(keep),'modified_target':str(TARGET),'efi_unchanged':True,'other_graphics_unchanged':True,'runtime_verified':False,'video_test_performed':False,'reboot_performed':False}
   STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2));owner=HERE.stat();os.chown(STATE,owner.st_uid,owner.st_gid)
  except BaseException:
   if TARGET.exists():shutil.rmtree(TARGET)
   keep.rename(TARGET);raise
 finally:
  if stage.exists():shutil.rmtree(stage)
 print('已完成，仅替换视频插件；EFI和其他组件校验一致。未重启、未播放视频。')
if __name__=='__main__':main()
