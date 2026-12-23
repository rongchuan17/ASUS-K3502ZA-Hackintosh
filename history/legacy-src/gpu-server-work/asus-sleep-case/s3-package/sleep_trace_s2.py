"""Decode the fixed S2 RAM trace ABI; no kernel/system changes."""
import re, struct
EVENTS={1:'trace-published',10:'prepareToEnterWake-entry',11:'prepareToEnterWake-native-return',12:'prepareToEnterWake-wrapper-exit',20:'prepareToExitWake-entry',21:'prepareToExitWake-native-return',22:'prepareToExitWake-wrapper-exit',30:'prepareToEnterSleep-entry',31:'prepareToEnterSleep-native-return',32:'prepareToEnterSleep-wrapper-exit',40:'prepareToExitSleep-entry',41:'prepareToExitSleep-native-return',42:'prepareToExitSleep-wrapper-exit',50:'framebuffer-power-request',51:'framebuffer-native-call',52:'framebuffer-native-return',53:'framebuffer-fake-off-return',54:'framebuffer-fake-doze-sleep-return',55:'framebuffer-fake-on-return'}
def decode(text):
 m=re.search(r'"asus-sleepdiag-trace-s2"\s*=\s*<([0-9a-fA-F ]+)>',text)
 if not m:raise ValueError('S2 trace property absent')
 data=bytes.fromhex(m[1]);
 if len(data)!=5152:raise ValueError('S2 trace length mismatch')
 magic,ver,cap,n,size,*_=struct.unpack_from('<8I',data)
 if (magic,ver,cap,size)!=(0x32505341,2,128,40):raise ValueError('S2 trace header mismatch')
 events=[]
 for i in range(cap):
  seq,ev,ns,fb,power,life,detail,end,reserved=struct.unpack_from('<IIQ6I',data,32+i*40)
  if not seq or seq!=end or seq>n or n-seq>=cap:continue
  events.append(dict(sequence=seq,event=EVENTS.get(ev,'unknown-'+str(ev)),event_id=ev,uptime_ns=ns,fb_index=fb,power_state=power,lifecycle_state=life,detail=detail))
 return dict(version=ver,next_sequence=n,events=sorted(events,key=lambda e:e['sequence']),note='RAM only; a missing later event is not proof its function was never reached. Live snapshots may miss or tear concurrent records.')
