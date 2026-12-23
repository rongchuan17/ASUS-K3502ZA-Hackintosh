from pathlib import Path
import statistics
d=Path(__file__).resolve().parent
def vals(s):
    return dict(f.split('=') for f in s.split() if '=' in f)
allrows=[]
for f in ('ab.log','controls.log'):
    cases=(d/f).read_text().split('process controls ')[1:]
    assert len(cases)==(6 if f=='ab.log' else 4)
    for j,case in enumerate(cases):
        lines=case.strip().splitlines()
        env=vals(lines.pop(0))
        variant=int(vals(lines.pop(0))['variant']) if f=='controls.log' else 0
        modes=['','upgrade','rb','cg']
        label=['base','texture','event','released'][variant]
        if f=='ab.log':label=['base','off_all','off_rb','off_cg','off_sched','base'][j]
        assert len(lines)==16
        counts=[0]*4
        for i,line in enumerate(lines):
            v=vals(line)
            mode=int(v['mode'])
            which=modes[mode]
            assert i//4==mode and v['status']=='4' and int(v['budget'])==(25 if i%4==0 else 80)
            active=bool(mode and variant not in [1,2] and env[['','sched_off','rb_off','cg_off'][mode]]=='0')
            assert all(int(v[key])==(key==which and active) for key in modes[1:])
            timed=int(v['timeout'])
            assert timed==(active and variant!=3)
            if variant!=3:assert int(v['callback_ended_before_release'])==timed
            duration=float(v['scheduled_ms' if mode==1 else 'commit_ms'])
            if timed:assert duration>=int(v['budget']) and float(v['callback_ms'])>=int(v['budget'])
            counts[mode]+=timed
            allrows.append((label,mode,timed,duration,int(v['budget']),active))
        print(label,env,'timeouts by mode',counts)
print('commands',len(allrows),'completed',len(allrows),'callback timeouts',sum(v[2] for v in allrows))
for m in range(4):
    a=[v for v in allrows if v[0]=='base' and v[1]==m]
    print('default',m,'timed',sum(v[2] for v in a),'of',len(a))
    for budget in (25,80):
        seq=[v[3] for v in a if v[4]==budget]
        print(budget,'ms budget, measured ms min/median/max',min(seq),statistics.median(seq),max(seq))
assert len(allrows)==160
for log in ('kernel.log','stop.log'):
    s=(d/log).read_text().splitlines()
    a=s.index('-O2')
    b=next(i for i,q in enumerate(s) if q.startswith('-O1 '))
    assert s[a+1:b]==s[b+1:]
    assert len(s[b+1:])==13
    print(log,'O2 and sanitizers agree')
print('VERIFIED')
