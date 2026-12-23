#!/usr/bin/env python3
"""macOS 单变量睡眠对照：仅将接电配置的 hibernatemode 从 3 临时改为 0。"""
import argparse,datetime,hashlib,json,os,pathlib,subprocess,sys
ROOT=pathlib.Path(__file__).resolve().parent
STATE=ROOT/'hibernate-control-active.json'

def run(args):
 p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=60)
 if p.returncode:raise RuntimeError(p.stdout.decode(errors='replace').strip())
 return p.stdout.decode(errors='replace')
def save(path,obj):
 with path.open('w') as f:json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
def config():
 raw=run(['/usr/bin/pmset','-g','custom']);d={};profile=None
 for line in raw.splitlines():
  if line and not line[0].isspace() and line.endswith(':'):profile=line[:-1];d[profile]={}
  elif profile and line.strip():
   key,value=line.strip().split(None,1);d[profile][key]=value
 return raw,d

def restore(state):
 _,current=config();value=current.get('AC Power',{}).get('hibernatemode');original=state['before_config']['AC Power']['hibernatemode']
 if value not in ['0',original]:raise RuntimeError('当前接电 hibernatemode 已变为 '+str(value)+'，请先人工核对；未覆盖新设置。')
 if value!=original:run(['sudo','-n','/usr/bin/pmset','-c','hibernatemode',original])
 raw,after=config()
 if after.get('AC Power',{}).get('hibernatemode')!=original:raise RuntimeError('恢复验证失败，请保留本文件并告知。')
 state.update(phase='restored',restored_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),after_restore_config=after)
 save(STATE,state);print('已恢复接电 hibernatemode = '+original+'。未改其他电源参数。')

def matching_test(state):
 tests=[];started=datetime.datetime.fromisoformat(state['created_utc'])
 for p in (ROOT/'tests').glob('*/test.json'):
  t=json.loads(p.read_text())
  if t.get('boot_uuid')==state['boot_uuid'] and datetime.datetime.fromisoformat(t['time']['utc'])>=started:tests.append(p)
 if not tests:return None
 return max(tests,key=lambda p:p.parent.name)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['test','after','restore','status']);p.add_argument('--ready',action='store_true');a=p.parse_args()
 if a.action=='test' and not a.ready:p.error('请先保存工作，再显式使用 test --ready。')
 if sys.platform!='darwin':sys.exit('此工具仅用于 macOS。')
 if a.action=='status':
  print(STATE.read_text() if STATE.exists() else '没有进行中的休眠模式对照。');return
 if not sys.stdin.isatty():sys.exit('请在本机可交互的终端运行。')
 if subprocess.run(['sudo','-v']).returncode:sys.exit('认证未通过，未请求睡眠。')
 if a.action in ['after','restore']:
  if not STATE.exists():sys.exit('没有可恢复的对照记录。')
  state=json.loads(STATE.read_text())
  if state.get('phase')=='restored':print('接电休眠模式已恢复。');return
  if a.action=='after':
   candidate=matching_test(state)
   latest=max((ROOT/'tests').glob('*/test.json'),default=None,key=lambda p:p.parent.name)
   if candidate is not None and candidate==latest:
    rc=subprocess.run([sys.executable,str(ROOT/'sleep-case.py'),'after']).returncode
    state['after_capture_exit_code']=rc;state['test_directory']=str(candidate.parent);save(STATE,state)
   else:print('未找到唯一关联的最新睡眠测试，未混用其他测试日志；先恢复参数。')
  restore(state);return
 if STATE.exists() and json.loads(STATE.read_text()).get('phase')!='restored':sys.exit('已有未结束对照，请先运行 after 或 restore。')
 identities=json.loads((ROOT/'config-identity.json').read_text());cfg=pathlib.Path('/Volumes/OC/EFI/OC/config.plist')
 digest=hashlib.sha256(cfg.read_bytes()).hexdigest()
 if digest not in [identities['normal_sha256'],identities['native_framebuffer_sha256']]:sys.exit('磁盘配置不是已核对的正常或原生 framebuffer 加速配置，未改参数。')
 native=digest==identities['native_framebuffer_sha256']
 args=run(['/usr/sbin/sysctl','-n','kern.bootargs']).split()
 if ('-ngreenfbdpms' in args)!=native:sys.exit('实际启动参数与所选 framebuffer 配置不符，请先手动重启。')
 expected=json.loads((ROOT/'build-identity.json').read_text())['uuid']
 if expected not in run(['sudo','-n','/usr/bin/kmutil','showloaded']):sys.exit('本次未加载预期 S2 版本，未改参数。')
 if "Now drawing from 'AC Power'" not in run(['/usr/bin/pmset','-g','batt']):sys.exit('请接电后再测试，未改参数。')
 raw,before=config()
 if before.get('AC Power',{}).get('hibernatemode')!='3':sys.exit('当前接电 hibernatemode 不是预期基线 3，请先核对。')
 state=dict(framebuffer_variant='native' if native else 'fake-baseline',phase='prepared',created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),boot_uuid=run(['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).strip(),before_config=before,before_raw=raw,only_change='AC Power hibernatemode 3 -> 0')
 if STATE.exists():
  history=ROOT/('hibernate-control-history-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.json');history.write_bytes(STATE.read_bytes())
 save(STATE,state)
 try:
  run(['sudo','-n','/usr/bin/pmset','-c','hibernatemode','0'])
  raw,after=config();expected_config=json.loads(json.dumps(before));expected_config['AC Power']['hibernatemode']='0'
  if after!=expected_config:raise RuntimeError('修改后的参数不符合单变量预期。')
  state.update(phase='active',test_config=after);save(STATE,state);os.sync()
  print('已备份原参数，仅将接电 hibernatemode 3 → 0；随后执行一次 S2 受控睡眠。',flush=True)
  print('恢复桌面或重启回来后，请运行本工具 after，先取证再恢复为 3。',flush=True)
  rc=subprocess.run([sys.executable,str(ROOT/'sleep-case.py'),'sleep','--ready']).returncode
  if rc:restore(state);sys.exit('睡眠工具返回错误；原参数已恢复，请告知终端提示。')
 except Exception:
  restore(state);raise
if __name__=='__main__':main()
