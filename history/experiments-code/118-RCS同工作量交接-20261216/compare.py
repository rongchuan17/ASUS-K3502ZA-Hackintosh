from pathlib import Path
import sys,statistics as st,json,collections,re,ast
for n in sys.argv[1:]:
 d=json.load(open(n+'-after.json'))
 a=json.load(open(n+'-before.json'))
 assert d['session']==a['session'] and not d['issues']+a['issues']
 for k,v in d['counters'].items():
  if k.startswith(('csb-','bcs5-')):assert v==a['counters'][k]
 temp=max(ast.literal_eval(re.search('samples (.*)',Path(n+'.log').read_text())[1]))
 data=[list(map(int,l.split())) for l in Path(n+'.txt').read_text().splitlines()]
 assert d['phase']['events'][0][0]<data[0][2]/1e3 and d['phase']['snapshot_ns']>data[-1][8]
 print(n,temp,len(data))
 groups=collections.defaultdict(list)
 for i,mode,t,m,r,a,b,c,f,gs,ls,ms in data[2 if n=='a' else 6:]:
  assert t<=m<=r<=f and t<=a<=f and t<=b<=f and m<=c<=f
  z=max(a,b);y=min(a,b)
  ev=[age for entry,age,cost,k,ok,new in d['phase']['events'] if k=='rcs' and ok and not new and t<=(entry-age)*1000 and entry*1000<=f and age<16383]
  groups[mode].append(((c-m)/1000,(z-t)/1000,(f-t)/1000,(m-t)/1000,(y-t)/1000,(z-c)/1000,max(ev,default=0)))
 for mode,rows in sorted(groups.items()):
  print('mode',mode,len(rows),'medians',*[round(st.median(v)) for v in zip(*rows)],'marker over8ms',sum(v[0]>8333 for v in rows),'early by >500us',sum(v[5]>500 for v in rows),'total',round(sum(v[2] for v in rows)))
