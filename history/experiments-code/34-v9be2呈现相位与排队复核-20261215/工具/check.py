from replay import *
from guard import Monitor
import json
from datetime import datetime
def ms(t):return datetime.strptime(t,'%H:%M:%S.%f')
old=dirn=next(root.glob('31-v9be2并发*'))/'证据'
incident=json.loads((a/'incidents.json').read_text())
summary=[]
for i,(b,e,tag) in enumerate([('08:01:20','08:06:38','080221'),('08:36:45','08:41:39','083718')]):
 data=incident['incidents'][i]
 boot=data['boot'];watch=Monitor(boot)
 seq=[s for f in ([old/'fault-events.log',old/'followup.log',old/'reboot-events.log'] if not i else [a/'second.log']) for s in f.read_text().splitlines() if s.startswith('2026-12-15 ') and b<=s[11:23]<e]
 log=[x for l in sorted(seq,key=lambda v:v[:23]) if (x:=watch.feed(boot,l))]
 statuses=[x for x in log if x['event']=='stop_new_tests']
 repeats=[x for x in log if x['event']=='recurring_compute_timeout']
 check(len(statuses)==1 and statuses[0]['channel']==1 and repeats[0]['channel']==28-i,tag)
 waits=[z for z in csv.DictReader((a/'wait-chain.csv').open()) if z['tag']==tag]
 check(len(waits)==[19,21][i] and all(int(w['requested'])-int(w['gpu_stamp'])==8 for w in waits),'gap')
 summary.append(dict(tag=tag,stop=statuses[0]['time'][11:],second_skip=repeats[0]['time'][11:],idx=28-i,first_termination_wait=waits[0]['wait'],margin_seconds=(ms(waits[0]['wait'])-ms(repeats[0]['time'][11:])).total_seconds()))
 check(data['last_unobserved']==i,'incomplete trace')
 check(all('finishEvent' in spin['functions'][1][1] for spin in data['stacks']),'owner')
 check(max(data['offset_ms_counts'].keys())==str(i),'pair offset')
 check(data['gpu']['ring_delta']==264 and data['gpu']['rcs']['ACTHD']=='0x0a000140','rcs')
table('alerts.csv',summary)
def sample(n,c=27,op='Skipped'):
 return '2026-12-15 08:37:%02d.000 F  kernel[0:6f] (IOAcceleratorFamily2) GPURestart%s stampIdx=%d type=2'%(n,op,c)
g=Monitor('a')
check(not g.feed('a',sample(1)),'no reset')
check(g.feed('a',sample(2,1,'Begin'))['event']=='stop_new_tests','stop')
for l in [sample(3),sample(3),sample(4,28),sample(5,32),sample(6,32),sample(25)]:check(not g.feed('a',l),'false alarm')
check(g.feed('a',sample(30))['channel']==27,'repeat')
for sid,sec in [('a',27),('b',35)]:
 try:g.feed(sid,sample(sec))
 except ValueError:pass
 else:raise ValueError('accepted invalid series')
def rows(n):return list(csv.DictReader((a/n).open()))
phase=rows('phase.csv'); model=rows('model.csv')
check(len(phase)==48 and sum(int(v['shown']) for v in phase)==74791 and sum(int(v['within1']) for v in phase)==74790,'display')
for ver,steps,edge in [('12',35,2206),('14',0,0)]:
 part=[x for x in model if x['mode']==ver]
 check(len(part)==5 and sum(int(z['n']) for z in part)==5910,'count')
 check(sum(int(z['steps_over_2ms']) for z in part)==steps and sum(int(z['near_edge']) for z in part)==edge,'changes')
 if ver=='12':check(all(float(x['max_error_ms'])<.00001 and not int(x['slot_mismatch']) for x in part),'old path')
for left,right in zip(model[::2],model[1::2]):check(left['tag']==right['tag'] and left['skipped_slots']==right['skipped_slots'],'coverage')
for label in (31,32,33):
 folder=next(root.glob(str(label)+'-v9be*'))
 for l in (folder/'SHA256SUMS.txt').read_text().splitlines():
  h,n=l.split('  ',1)
  check(hashlib.sha256((folder/n).read_bytes()).hexdigest()==h,n)
print('PASS incident replay, boot fences, 48 frame series, 5 timing replays, checksums 31-33')
print(summary)
costs=rows('recovery-cost.csv')
for tag,count,seconds,median,other in [('080221',40,131242,3203.5,13),('083718',41,140633,3510,10)]:
 cc=[z for z in costs if z['tag']==tag]
 check(len(cc)==count and sum(z['waiting_on'] in ['32','33'] for z in cc)==other,'thread groups')
 completed=[int(z['elapsed_ms']) for z in cc if z['skipped']]
 check(len(completed)==40 and sum(completed)==seconds and st.median(completed)==median,'cost')
 term=[z for z in cc if z['thread']=='0x6f']
 check([(z['dequeue'],z['skipped'] or 'unobserved') for z in term]==[(z['dequeue'],z['skipped']) for z in rows('wait-chain.csv') if z['tag']==tag],'independent extraction')
native=[z for z in phase if z['tag'] in ['bc-other','be2-chat','be2-other']]
delta=[100*(int(z['edge_miss'])/int(z['edge'])-int(z['center_miss'])/int(z['center'])) for z in native if min(int(z['edge']),int(z['center']))>=50]
check(len(delta)==11 and sum(d>0 for d in delta)==10 and round(st.median(delta),2)==7.81,'paired rates')
for mode,freq,short,maxerr in [('12',672,648,7.39588),('14',95,0,0.00451)]:
 m=[z for z in model if z['mode']==mode]
 check([sum(int(z[k]) for z in m) for k in ('anchored','updates','short_span','skipped_slots')]==[5887,freq,short,176],'timing')
 check(max(float(z['max_request_step_error_ms']) for z in m)==maxerr,'step error')
dup=0
for p in (base/'证据/traces').glob('*/frames.csv'):
 anchors=[z['anchor_after'] for z in read(p) if z['anchor_after']]
 dup+=sum(x==y for x,y in zip(anchors,anchors[1:]))
check(dup==376,'duplicate anchors')
check((a/'lab-model.c').read_text()==generate(r/'候选/phase-control.m'),'lab extraction')
with tempfile.TemporaryDirectory(dir=r) as tmp:
 exe=Path(tmp)/'model'
 sp.run(['/usr/bin/clang','-O2','-Wall','-Werror',a/'lab-model.c','-o',exe],check=True)
 P=1/120
 for t in [10,10000,300000]:
  anchors=[t,t+2*P+.0001,t+2*P+.0001,t+P+.0003,t+119*P+.00001,t+120*P+.00008,t+120*P+.00008]
  data=''.join('%.12f %.12f %.12f\n'%(x+.1,x+.05,x) for x in anchors)
  rr=[list(map(float,s.split())) for s in sp.run([exe,'14',str(P)],input=data,text=True,capture_output=True,check=True).stdout.splitlines()]
  check(rr[1][1]!=rr[0][1] and rr[1][1:3]==rr[2][1:3]==rr[3][1:3] and rr[5][1:3]==rr[6][1:3],'duplicate and stale feedback')
  check(rr[4][2]==rr[0][2] and rr[5][2]!=rr[4][2],'period threshold')
  ref=rr[4][1]+120*P
  check(abs(rr[5][1]+120*rr[5][2]-(ref+.03*(anchors[5]-ref)))<1e-9,'phase discontinuity')
print('PASS 80 paired events and 1 open, per-run rates, timing summaries, 376 repeated anchors, synthetic repeated/stale feedback, 119/120 boundary and phase continuity')
