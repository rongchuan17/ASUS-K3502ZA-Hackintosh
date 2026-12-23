from pathlib import Path
import json,re,ast,statistics
base=next(Path('..').glob('79-*'))
def metrics(p):
 l=p.read_text()
 assert 'v4.34:order ' in l and 'TIMING invalid=0 compute_start_before_render_end=0' in l and 'handoffs=3216' in l
 rev=int(re.search('KFIRST (.)',l)[1])
 start=int(re.search('STAGE 201 (.+)',l)[1])/1e9
 end=int(re.search('STAGE 300 (.+)',l)[1])/1e9
 cmds=[list(map(int,t.split()[1:])) for t in l.splitlines() if t.startswith('CMD ')]
 assert len(cmds)==16 and all(x[2]==rev for x in cmds if x[1]==0)
 y=[float(t.split()[5]) for t in (p.parent/(p.name[:2]+'.txt')).read_text().splitlines()]
 y=[t for t in y if start-.05<=t<=start+.2]
 return [rev,round((end-start)*1000,3),round(max(x[5]-x[4] for x in cmds if x[1]==0)/1e6,3),round(max(b-a for a,b in zip(y,y[1:]))*1e3,3)]
for i in range(4):
 n=str(i+4)+'C'
 a=metrics(base/(str(i)+'C-dual.log'))
 b=metrics(Path(n+'-dual.log'))
 assert a[0]==b[0]
 print(n,'K' if b[0] else 'R',a[1:],b[1:])
print('temps',[max(ast.literal_eval(l[6:])) for l in (Path('cooled.log').read_text()+Path('resume.log').read_text()).splitlines() if l.startswith('temps ')])
