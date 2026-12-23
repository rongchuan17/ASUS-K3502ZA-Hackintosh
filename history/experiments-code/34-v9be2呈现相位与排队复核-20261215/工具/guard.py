"""Passive parser for text already produced by macOS. No access to IOKit, no device or process control."""
import re
from dataclasses import dataclass,field
from datetime import datetime
@dataclass
class Monitor:
    session:str
    reset:object=None
    previous:dict=field(default_factory=dict)
    latest:object=None
    seen:set=field(default_factory=set)
    stopped:bool=False
    def feed(self,session,line):
        if not session or session!=self.session:raise ValueError('boot mismatch')
        if 'kernel[0:' not in line or '(IOAcceleratorFamily2)' not in line:return
        p=re.search(r'(GPURestartBegin|GPURestartEnd|GPURestartSkipped) stampIdx=(\d+) type=(\d+)',line)
        if not p:return
        t=datetime.strptime(line[:23],'%Y-%m-%d %H:%M:%S.%f')
        name,ch,kind=p.groups();idx=int(ch)
        key=(t,name,ch,kind)
        if key in self.seen:return
        if self.latest and t<self.latest:raise ValueError('time reversal')
        self.latest=t;self.seen.add(key)
        if name=='GPURestartBegin':
            self.previous.clear();self.stopped=True;self.reset=t
            return dict(time=line[:23],event='stop_new_tests',channel=idx)
        if name!='GPURestartSkipped' or not 24<=idx<=31 or not self.reset:return
        if (t-self.reset).total_seconds()>180:return
        last=self.previous.get((ch,kind))
        self.previous[ch,kind]=t
        if last and 0<(t-last).total_seconds()<=15:
            return dict(time=line[:23],event='recurring_compute_timeout',channel=idx)
