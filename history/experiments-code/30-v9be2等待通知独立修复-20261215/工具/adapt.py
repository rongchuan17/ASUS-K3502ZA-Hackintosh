from live import *
import shutil
p=next(root.parent.glob('29-v9be2驱动并发*'))/'工具'
for name in ['context','bench421','mix421','suite421','reference421','audit_draw421','collect421','frames','accept','jitter','verify421','screen_table','enqueue_compare','disjoint','disjoint_check','manifest','default']:
 s=(p/(name+'.py')).read_text()
 s=s.replace('67d7c0318577ba35439823546933786f0f4ec988be46024adfffee5b38274a7c','d44090133e7964d0bc971ab3ecc8bd0a2024a74e74360681f86aa0be0a404c67')
 s=s.replace('421','422').replace('4.21','4.22')
 if name=='default':s=s.replace("and (name=='v417' or int(m)!=4)","")
 if name=='manifest':s=s.replace('显卡驱动并发修复与验收.md','显卡驱动等待通知修复对照.md')
 if name=='reference421':s=s.replace("enumerate('ACCAACCA')","enumerate('CAACCAAC')")
 if name=='accept':s=s.replace("enumerate('ACCAACCA')","enumerate('CAACCAAC')")
 if name=='verify421':s=s.replace("['drawing','mixed','disjoint']","['drawing','disjoint']")
 (scripts/(name.replace('421','422')+'.py')).write_text(s)
for filename in ['default.m','enqueue.mm','enqueue','disjoint.mm','disjoint']:
 shutil.copy2(p/filename,scripts/filename)
 check(sha(p/filename)==sha(scripts/filename),'copy')
a=load(evidence/'initial.json')
check(a['session']==load(p.parent/'证据/initial.json')['session'] and a['mode']==standard,'boot')
save(evidence/'start.json',a['state'])
