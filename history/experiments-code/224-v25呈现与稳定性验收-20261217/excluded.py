from analyze import *
p=Path('c1')
if (p/'ok').exists():raise ValueError('expected excluded run')
lines=(p/'meta').read_text().splitlines()
assert lines[0][6:]==next(l[4:] for l in lines if l.startswith('end '))
assert lines[-1].split()[1:]==['480','534','54','480','480','0','1']
assert all(health.inspect(json.loads((p/(f+'.json')).read_text()))==([],[]) for f in ('before','after'))
r=[Row(*map(float,l.split())) for l in (p/'frames').read_text().splitlines()]
assert len(r)==480 and all(x.state==4 for x in r)
hz=float(next(l for l in lines if l.startswith('profile ')).split()[2])
v=measure(r[60:],hz)
v['power']=power(p,r[60].shown,r[-1].shown)
v['zero']=[int(x.idx) for x in r if not x.shown]
v['postMax']=max(int(l.split()[3]) for l in (p/'power').read_text().splitlines() if l.startswith('post '))
assert v['postMax']>=90
print(json.dumps(dict(excluded='post thermal stop',data=v),indent=2))
