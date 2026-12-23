from pathlib import Path
import statistics as st,json,datetime,csv,math,ast
e=Path(__file__).resolve().parents[1]/'证据'
def lines(n):return (e/n).read_text().splitlines()
def pct(a,p):return round(sorted(a)[math.ceil(p*len(a))-1],3)
def kb(a):return round(sum(a)*8/1000/len(a),2)
for chunk in (e/'rate1080.txt').read_text().split('SUSTAINED ')[1:]:
 a=[int(x.split()[-1]) for x in chunk.splitlines() if x.startswith('segment')]
 assert len(a)==60
 print(chunk.split()[0],len(a),kb(a),kb(a[:10]),kb(a[10:]),kb(a[30:]),kb(a[-10:]))
for file in ['cadence.txt','cadence-last.txt']:
 if not (e/file).exists():continue
 for l in lines(file):
  i,p,s=l.split(' ',2);x=ast.literal_eval(s);r=x['phases'][p]
  print('D1',i,p,*[r[k] for k in ['gaps','exact_2cycle_pct','gap_p99_ms','tick_to_shown_p50_ms']],x['header'])
stats=list(map(json.loads,lines('stats.jsonl')))
a=list(csv.DictReader(lines('load.csv')))
print('D4',len(stats),max(v for x in stats for k,v in x['stats'].items() if 'utilization' in k.lower()))
for p in '12':
 b=[x for x in a if x['phase']==p]
 u=[x['xe'] for x in stats if float(b[0]['wall'])+.8<datetime.datetime.fromisoformat(x['when']).timestamp()<float(b[-1]['wall'])]
 print(p,len(b),len(set(x['x'] for x in b)),len(u),st.median(x['xe-perf-submits-last-1s'] for x in u),u[-1]['xe-perf-rb-submits-ccs']-u[0]['xe-perf-rb-submits-ccs'])
for k in '012':
 t=[float(row[6]) for row in csv.reader(lines('preview.txt')) if row[0]=='time' and row[2]==k and int(row[3])>=4]
 print('D3',k,len(t),pct(t,.5),pct(t,.95),sum(x>33.3333 for x in t))
if (e/'quiet.jsonl').exists() and len(lines('quiet.jsonl'))==2:
 a,b=map(json.loads,lines('quiet.jsonl'))
 for k,v in a['proc'].items():
  if v[0]=='WindowServer':print('D5',k,(b['proc'][k][1]-v[1])/(b['t']-a['t']),v[2],b['proc'][k][2])
for off in ['0','4']:
 r=[a for a in csv.reader(lines('copy.txt')) if a[2]==off]
 assert len(r)==34 and all(int(a[5])==0 for a in r)
 print('copy',off,'wall/gpu',*[round(st.median(float(a[i]) for a in r[2:]),3) for i in (3,4)])
for k in '012':
 t=[float(row[6]) for row in csv.reader(lines('large.txt')) if row[0]=='time' and row[2]==k and int(row[3])>=4]
 print('D3-large',k,len(t),pct(t,.5),pct(t,.95),sum(x>33.3333 for x in t))
