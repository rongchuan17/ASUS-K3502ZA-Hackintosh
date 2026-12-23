from pathlib import Path
import csv,statistics as st,subprocess as sp,tempfile,hashlib,math
r=Path(__file__).resolve().parents[1];a=r/'证据'; root=r.parent
base=next(root.glob('27-v9be呈现时序*'))
def check(cond,reason):
 if not cond:raise ValueError(reason)
def table(name,rows):
 with (a/name).open('w') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def read(p):
 return [{k:float(x) for k,x in row.items()} for row in csv.DictReader(p.open())]
def snippet(p):
 s=p.read_text()
 lo=s.index('double tPresent = m->target + slackPeriods * period;',s.index('} else if (mode == 12 ||'))
 hi=s.index('[c presentDrawable:dr atTime:tPresent];',lo)
 return s[lo:hi].replace('atomic_load(&g_haveAnchor)','obs>0.0').replace('loadDoubleAtomic(&g_anchorBits)','obs')
def generate(p):
 seen='double pllSeen=0.;' if 'pllSeen' in snippet(p) else ''
 return '''#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdbool.h>
#define YES true
typedef struct {double target,start,anchorBefore,finalPresentAt,anchorAfter,anchorChanged,pllOrigin,pllSlot,skippedSlots;} Frame;
int main(int argc,char **argv){
 if(argc!=3)return 1;
 int mode=atoi(argv[1]);
 const double period=atof(argv[2]),slackPeriods=2.;
 double pllOrigin=0.,pllPeriod=period,pllLastAnc=0.;
 bool parityInit=false; long long lastParityGridSlot=0;
 '''+seen+'''
 Frame z,*m=&z;
 double obs;
 while(scanf("%lf%lf%lf",&m->target,&m->start,&obs)==3){
  double prior=pllPeriod,span=(obs-pllLastAnc)/prior;
  '''+snippet(p)+'''
  printf("%.12f %.12f %.12f %.0f %.0f %.9f %.12f\\n",m->finalPresentAt,pllOrigin,pllPeriod,m->pllSlot,m->skippedSlots,span,prior);
 }
 return 0;
}'''
def q(x,f=.99):return sorted(x)[int((len(x)-1)*f)]
def replay(d,cmd):
 raw=read(d/'frames.csv'); ticks=read(d/'frames.csv.ticks')
 ts={int(x['seq']):x for x in ticks if x['submitted']}
 check(len(raw)==len(ts),'ticks')
 shown={round(x['shown'],6):x['shown'] for x in ts.values() if x['shown']>0}
 period=st.median([(x['requested']-x['target'])/2 for x in ts.values() if not raw[0]['anchor_after'] and x['seq']<4])
 check(abs(period-1/120)<1e-6,period)
 data=[]
 for x in raw:
  t=ts[int(x['tick_seq'])]
  check(abs(t['requested']-x['final_present_at_t'])<.0000006,'request')
  anchor=x['anchor_after']
  if anchor:
   observed=shown.get(anchor)
   if observed is None:observed=min(shown.values(),key=lambda z:abs(z-anchor))
   check(abs(observed-anchor)<=.000000501 and observed<=t['commit']+.000001,'observed anchor')
   anchor=observed
  data.append((t['target'],t['start'],anchor,t['requested']))
 inp=''.join('%.12f %.12f %.12f\n'%x[:3] for x in data)
 groups=[]
 for v,m in [('orig',12),('lab',12),('lab',14)]:
  lines=sp.run([cmd[v],str(m),str(period)],input=inp,text=True,capture_output=True,check=True).stdout.splitlines()
  rr=[list(map(float,l.split())) for l in lines]
  check(len(rr)==len(raw),'length');groups.append(rr)
 check(groups[0]==groups[1],'mode12 divergence')
 rows=[]
 for rd,mode in [(groups[0],12),(groups[2],14)]:
  valid=[(x,y) for x,y in zip(rd,data) if y[2]]
  errors=[abs(t[0]-x[3])*1e3 for t,x in zip(rd,data)]
  dev=[abs((x[0]-y[0])/period-math.floor((x[0]-y[0])/period)-.5)*period*1e3 for x,y in valid]
  lead=[(x[0]-y[1])*1e3 for x,y in valid]
  shifts=[abs((x[0]-z[0])-(2+x[4])*period)*1e3 for (z,_),(x,_) in zip(valid,valid[1:])]
  changed=[x for x,y in valid if x[2]!=x[6]]
  rows.append(dict(tag=d.name,mode=mode,n=len(raw),anchored=len(valid),updates=len(changed),short_span=sum(t[5]<119.5 for t in changed),max_error_ms=round(max(errors),6) if mode==12 else '',slot_mismatch=sum(x[3]!=y['pll_slot'] for x,y in zip(rd,raw)) if mode==12 else '',phase_dev_p99_ms=round(q(dev),4),near_edge=sum(v>period*375 for v in dev),max_request_step_error_ms=round(max(shifts),5),steps_over_2ms=sum(v>2 for v in shifts),lead50_ms=round(st.median(lead),4),lead99_ms=round(q(lead),4),skipped_slots=int(sum(x[4] for x in rd))))
 return rows
if __name__=='__main__':
 records=[]
 with tempfile.TemporaryDirectory(dir=r) as d:
  cmd={}
  for name,src in [('orig',base/'工具/trace.m'),('lab',r/'候选/phase-control.m')]:
   path=Path(d)/name;cmd[name]=path
   c=a/(name+'-model.c');c.write_text(generate(src))
   sp.run(['/usr/bin/clang','-O2','-Wall','-Wextra','-Werror',c,'-o',path],check=True)
  for p in sorted((base/'证据/traces').glob('*/frames.csv')):
   records.extend(replay(p.parent,cmd))
 table('model.csv',records)
 for x in records:print(*x.values())
