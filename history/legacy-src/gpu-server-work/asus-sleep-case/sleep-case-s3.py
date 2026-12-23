#!/usr/bin/env python3
"""有时限的 S3 诊断采集；仅 sleep --ready 请求一次睡眠。必须先获得本轮测试确认。"""
import argparse,datetime,hashlib,json,os,pathlib,re,shutil,subprocess,sys,time
from sleep_trace_s2 import decode
from power_trace_s3 import decode as decode_power
ROOT=pathlib.Path(__file__).resolve().parent
OC=pathlib.Path('/Volumes/OC/EFI/OC')
def stamp():return datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
def now():return dict(local=datetime.datetime.now().astimezone().isoformat(),utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),monotonic=time.monotonic())
def write(path,data):
 with path.open('w') as f:json.dump(data,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
def command(cmd,timeout=45):
 try:
  p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout)
  return p.returncode,p.stdout
 except subprocess.TimeoutExpired as e:return 124,(e.stdout or b'')+b'\nCOMMAND TIMED OUT\n'
def boot():return command(['/usr/sbin/sysctl','-n','kern.bootsessionuuid'])[1].decode(errors='replace').strip()
def inventory():
 result=[]
 for p in pathlib.Path('/Library/Logs/DiagnosticReports').rglob('*'):
  if not p.is_file() or not(p.suffix in ['.panic','.ips','.gpuRestart','.shutdownStall'] or 'sleep' in p.name.lower()):continue
  try:result.append(dict(path=str(p),size=p.stat().st_size,mtime=p.stat().st_mtime,sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
  except OSError as e:result.append(dict(path=str(p),error=str(e)))
 return result
def mode():
 cfg=json.loads((ROOT/'config-identity.json').read_text())
 digest=hashlib.sha256((OC/'config.plist').read_bytes()).hexdigest()
 if digest==cfg['normal_sha256']:return 'accelerated'
 if digest==cfg['control_sha256']:return 'no-experimental-gpu'
 if digest==cfg.get('native_framebuffer_sha256'):return 'native-framebuffer-power'
 return 'unrecognized-config'
def capture(out,prior=None):
 out.mkdir(parents=True,exist_ok=False)
 status={}
 commands=[('dmesg-early',['sudo','-n','/sbin/dmesg']),
  ('system',['/usr/sbin/sysctl','kern.bootargs','kern.boottime','kern.bootsessionuuid']),
  ('loaded-kexts',['sudo','-n','/usr/bin/kmutil','showloaded']),
  ('patch-status',['/usr/sbin/ioreg','-lw0','-d','1']),
  ('pmset-custom',['/usr/bin/pmset','-g','custom']),('power-source',['/usr/bin/pmset','-g','ps']),('assertions',['/usr/bin/pmset','-g','assertions']),
  ('power-history',['/usr/bin/pmset','-g','log']),('schedule',['/usr/bin/pmset','-g','sched']),
  ('power-root',['/usr/sbin/ioreg','-lw0','-r','-n','IOPMrootDomain']),
  ('igpu',['/usr/sbin/ioreg','-lw0','-r','-n','IGPU']),
  ('accelerator',['/usr/sbin/ioreg','-lw0','-r','-c','IntelAccelerator']),
  ('displays',['/usr/sbin/system_profiler','SPDisplaysDataType'])]
 for name,args in commands:
  rc,data=command(args);(out/(name+'.txt')).write_bytes(data);status[name]=rc
 try:write(out/'sleep-trace-s2.json',decode((out/'patch-status.txt').read_text(errors='replace')))
 except ValueError as e:write(out/'sleep-trace-s2.json',dict(error=str(e)))
 try:write(out/'power-trace-s3.json',decode_power((out/'patch-status.txt').read_text(errors='replace')))
 except ValueError as e:write(out/'power-trace-s3.json',dict(error=str(e)))
 write(out/'capture-identity.json',dict(time=now(),boot_uuid=boot(),mode=mode(),command_exit_codes=status))
 reports=inventory();write(out/'diagnostic-report-inventory.json',reports)
 old={r.get('sha256') for r in (prior or []) if r.get('sha256')}
 delta=[r for r in reports if r.get('sha256') and r['sha256'] not in old]
 write(out/'report-delta.json',delta)
 if prior is not None:
  for item in delta:
   src=pathlib.Path(item['path']);rel=src.relative_to('/Library/Logs/DiagnosticReports');dst=out/'new-reports'/rel
   dst.parent.mkdir(parents=True,exist_ok=True)
   try:shutil.copyfile(src,dst)
   except OSError as e:write(dst.with_suffix(dst.suffix+'.error.json'),dict(error=str(e)))
 pred='process == "powerd" OR (process == "kernel" AND (eventMessage CONTAINS[c] "Sleep" OR eventMessage CONTAINS[c] "Wake" OR eventMessage CONTAINS[c] "ASUS-SLEEP" OR eventMessage CONTAINS[c] "FBDPMS" OR eventMessage CONTAINS[c] "hwSaveNVRAM" OR eventMessage CONTAINS[c] "GPU hang"))'
 rc,data=command(['sudo','-n','/usr/bin/log','show','--last','3h','--style','compact','--info','--debug','--predicate',pred],60)
 (out/'sleep-wake.txt').write_bytes(data);status['sleep-wake']=rc
 write(out/'command-exit-codes.json',status)
 return reports
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['collect','sleep','after']);p.add_argument('--ready',action='store_true');a=p.parse_args()
 if a.action=='sleep' and not a.ready:p.error('请先保存工作并取得本轮测试确认，再明确使用 sleep --ready。')
 if subprocess.run(['sudo','-v']).returncode:sys.exit('管理员验证失败，未请求睡眠。')
 runs=ROOT/'tests';runs.mkdir(exist_ok=True)
 if a.action=='after':
  candidates=sorted(runs.glob('*/test.json'))
  if not candidates:sys.exit('No marked test exists. Use collect for an unpaired baseline.')
  run=candidates[-1].parent;test=json.loads((run/'test.json').read_text());prior=json.loads((run/'before/diagnostic-report-inventory.json').read_text())
  out=run/('after-'+stamp());capture(out,prior)
  if (run/'live').exists():(run/'live/stop').write_text('after collection complete\n')
  write(out/'boot-comparison.json',dict(before=test['boot_uuid'],after=boot(),same_boot=test['boot_uuid']==boot(),note='A different boot proves a restart, not its cause; command return or screen blackout does not prove completed sleep.'))
 elif a.action=='collect':
  out=runs/('baseline-'+stamp());capture(out)
 else:
  run=runs/('test-'+stamp());run.mkdir();before=run/'before';capture(before)
  state=mode();loaded=(before/'loaded-kexts.txt').read_text(errors='replace');patch=(before/'patch-status.txt').read_text(errors='replace')
  expected=json.loads((ROOT/'build-identity.json').read_text())['uuid']
  if state!='accelerated':sys.exit('未请求睡眠：本轮只使用日常 S3 诊断配置，不启用原生显示电源或无加速对照。')
  if 'AC Power' not in (before/'power-source.txt').read_text().splitlines()[0]:sys.exit('未请求睡眠：请接入交流电，以便与此前对照保持一致。')
  if not re.search(r'(?m)^\s*hibernatemode\s+3\s*$',(before/'pmset-custom.txt').read_text().partition('AC Power:')[2]):sys.exit('未请求睡眠：交流电休眠配置与本轮基线不同，请先反馈，不自动更改。')
  blockers=(before/'assertions.txt').read_text(errors='replace').partition('System sleep preventers:')[2].strip()
  if blockers and blockers not in ['-None-','None']:
   sys.exit('Sleep NOT requested: system sleep preventer(s): '+blockers+'. This is not a valid system sleep control.')
  if state in ['accelerated','native-framebuffer-power']:
   actual_args=(before/'system.txt').read_text(errors='replace').splitlines()[0].split()[1:]
   if ('-ngreenfbdpms' in actual_args)!=(state=='native-framebuffer-power'):
    sys.exit('Sleep NOT requested: actual boot args do not match the selected framebuffer test config; restart manually first.')
   if expected not in loaded or '"asus-sleepdiag-nvramfix-state" = "applied"' not in patch or '"asus-sleepdiag-build" = "s3-v10-base"' not in patch:
    sys.exit('Sleep NOT requested: S3 loaded identity / applied NVRAM patch is not confirmed. Send this baseline for inspection.')
   if '"asus-power-routes-s3" = 63' not in patch:
    sys.exit('未请求睡眠：S3 六项诊断挂钩未全部确认。')
   try:power_state=decode_power(patch)
   except ValueError as e:sys.exit('未请求睡眠：'+str(e))
   if set(power_state['live_counters'])!={'push','submit','csbskip'}:
    sys.exit('未请求睡眠：S3 进度计数器不完整。')
  else:sys.exit('Sleep NOT requested: configuration differs from both inspected variants.')
  # Start a bounded reader before requesting sleep. No power assertions,
  # scheduled wake, daemon, or automatic second test are installed.
  live=run/'live'
  try:decode(patch)
  except ValueError as e:sys.exit('Sleep NOT requested: '+str(e))
  with (run/'collector-output.txt').open('wb') as output:
   monitor=subprocess.Popen(['sudo','-n',sys.executable,str(ROOT/'collect-live-s3.py'),str(live),'--seconds','180'],stdout=output,stderr=subprocess.STDOUT)
  deadline=time.monotonic()+8
  while not (live/'ready.json').exists() and monitor.poll() is None and time.monotonic()<deadline:time.sleep(0.1)
  if not (live/'ready.json').exists():
   live.mkdir(exist_ok=True)
   (live/'stop').write_text('readiness failed\n')
   details=(run/'collector-output.txt').read_text(errors='replace').strip()[:500]
   sys.exit('Sleep NOT requested: bounded live collector did not become ready. '+details+' Send this baseline.')
  test=dict(time=now(),boot_uuid=boot(),mode=state,event='about-to-request-sleep',observation='pending')
  write(run/'test.json',test);os.sync()
  subprocess.run(['/usr/bin/logger','-t','ASUS-SLEEP-TEST',str(run.name)+' '+state+' sleep request'])
  print('测试目录：',run,flush=True);print('仅请求一次睡眠。请等待60秒，再短按电源尝试唤醒；恢复或重启后运行本脚本 after。',flush=True)
  rc,data=command(['sudo','-n','/usr/bin/pmset','sleepnow'],30)
  write(run/'command-return.json',dict(time=now(),exit_code=rc,output=data.decode(errors='replace'),note='pmset returning is not proof of successful sleep or wake.'))
  return
 print('报告目录：',out)
 print('没有请求睡眠，没有修改电源或 EFI 设置。')
if __name__=='__main__':main()
