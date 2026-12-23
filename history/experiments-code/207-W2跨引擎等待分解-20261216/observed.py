from pathlib import Path
import os,sys,subprocess as sp,time,ctypes,json,concurrent.futures as cf,re,hashlib,contextlib
import glob;from guard import main
from threading import Event
def check(name):
 with open(name+'.json','x') as f,contextlib.redirect_stdout(f):rc=main('bcs5-ctx2-q5-slot3-gt1-q6-q7-w1-q8-w2')
 d=json.loads(Path(name+'.json').read_text())
 print(name,d['time'],d['issues'],d['observations'],flush=True)
 assert not rc and d['session']==json.load(open('boot.json'))['session']!='B40B7B7F-7BBB-456D-8CAF-8BD5C9D875B1'
 assert d["q6"]["rows"] and not d["rare"]["faultCount"] and d["observations"]==json.load(open("boot.json"))["observations"]
 ref=json.loads(Path("boot.json").read_text())
 assert d["observations"]==ref["observations"] and d["session"]==ref["session"]
 assert all(d["counters"][k]==ref["counters"][k] for k in ref["counters"] if k.startswith(("csb-","bcs5-")) or "wait-timeout" in k)
 assert not any(d["counters"]["ctx1-"+k+"-invalid"] for k in ("init","slot"))
 assert not any(d["counters"][k] for k in ["csb-sem-fix-abort","rcs-q-no-progress","slot1-changed"])
def temp():
 buf=(ctypes.c_uint*64)();sz=ctypes.c_size_t(256)
 if ctypes.CDLL(None).sysctlbyname(b'debug.xepm.sensors',buf,ctypes.byref(sz),None,0)!=0 or sz.value<16:raise RuntimeError('sensor')
 assert 1<=buf[3]<=110
 return buf[3]
