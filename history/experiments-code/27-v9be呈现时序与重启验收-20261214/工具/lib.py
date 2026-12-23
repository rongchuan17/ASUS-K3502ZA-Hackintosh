from pathlib import Path
import sys,json,subprocess as sp,time,re,statistics as stats,math,csv,hashlib
h=Path(__file__).resolve().parent
j=h.parent/'证据'
o=next(h.parents[1].glob('26-v9be系统级优化*'))
f=o/'工具';e=o/'证据'
sys.path.insert(0,str(f))
import post,daily,audit,readmeter
from audit import load,rows,pct,check,sha
from daily import save,v
from xepm import rapl,conf
w=e/'post/20261214-223933'
boot=load(w/'start.json')['runtime_details']['boot_session']
def session():
 x=post.state()
 check(x['runtime_details']['boot_session']==boot and x['install_details']==load(e/'start.json')['install_details'],'runtime drift')
 return x
def table(path,records):
 with path.open('w') as fp:
  writer=csv.DictWriter(fp,fieldnames=records[0]);writer.writeheader();writer.writerows(records)
