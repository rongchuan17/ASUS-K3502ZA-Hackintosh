"""Offline only. Feed samples chronologically within one known boot and stream."""
from math import isfinite
engines=tuple('perf-rb-submits-'+e for e in ('rcs','ccs','bcs'))
class Stall:
 def __init__(self,stream):
  if not stream:raise ValueError('stream')
  self.stream=stream;self.prev=None;self.armed=False;self.start=None;self.steps=0
 def feed(self,stream,r):
  if self.stream!=stream:raise ValueError('stream')
  if not isinstance(r,dict) or any(type(r.get(k)) not in (int,float) or not isfinite(r[k]) for k in ('wall','t','gt','unit',*engines)):raise ValueError('missing data')
  if any(type(r[k])!=int or r[k]<0 for k in (*engines,'gt','unit')) or r['unit']>31 or r['gt']>0xffffffff:raise ValueError('range')
  last=self.prev;self.prev=r
  if last is None:return
  dt=r['t']-last['t']
  if not .3<dt<2 or abs(r['wall']-last['wall']-dt)>.25 or last['unit']!=r['unit'] or any(r[k]<last[k] for k in engines):
   self.start=None;self.steps=0;self.armed=False
   return 'invalid_interval'
  moved=any(r[k]>last[k] for k in engines)
  watts=((r['gt']-last['gt'])&0xffffffff)/(1<<r['unit'])/dt
  if moved or not (4<=watts<150):
   self.start=None;self.steps=0;self.armed=moved
   return
  if not self.armed:return
  if self.start is None:self.start=last['t']
  self.steps+=1
  if self.steps>=2 and r['t']-self.start>=1.9:
   self.armed=False
   return 'stop_probe_no_progress'
