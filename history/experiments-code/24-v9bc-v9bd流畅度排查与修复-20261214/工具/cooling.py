from trial import *
fan='/usr/local/bin/asusfan'
def snap():
 s=json.loads(get(fan,'snapshot'))
 return s
def record(label):
 s=snap()
 (d/(label+'.fan.json')).write_text(json.dumps(s,indent=2)+'\n')
 print(label,s['CurrentMode'],s['CPUFanRPM'],s['LeaseActive'],s['RemainingAwakeSeconds'],flush=True)
 return s
if __name__=='__main__':
 raise SystemExit('历史对照已结束。保留代码以供核查，已停用直接执行。')
 d=e/'cooling';d.mkdir()
 health()
 orig=record('start')
 if orig['CurrentMode']!=0 or orig['LeaseActive'] or orig['RecoveryRequired'] or not orig['ProfileValid'] or not orig['FirmwareMatched'] or mode()!=base:raise RuntimeError('baseline changed')
 phase(d,'standard',base,15)
 health()
 s=record('before')
 if s['CurrentMode']!=0 or s['LeaseActive']:raise RuntimeError('manual change')
 reply=sp.check_output(['/usr/bin/osascript','-e','do shell script "/usr/local/bin/asusfan boost 130" with administrator privileges with prompt "限时使用原厂性能散热档 130 秒，之后驱动自动恢复标准档"'],timeout=110)
 (d/'boost.txt').write_bytes(reply)
 time.sleep(3)
 s=record('boosted')
 if s['CurrentMode']!=2 or not s['LeaseActive']:raise RuntimeError('boost unavailable')
 time.sleep(14)
 for i in range(2):
  tag='cool'+str(i+1)
  s=record(tag)
  if s['CurrentMode']!=2 or not s['LeaseActive']:break
  phase(d,tag,base,20)
 s=record('after')
 if s['LeaseActive']:time.sleep(min(42,s['RemainingAwakeSeconds']+4))
 s=record('restored')
 if s['LeaseActive'] or s['CurrentMode']!=0:raise RuntimeError('check restore')
 phase(d,'standard2',base,15)
 print('complete')
