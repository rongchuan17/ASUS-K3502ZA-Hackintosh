from pathlib import Path
s=Path('experiment.py').read_text()
def edit(a,b):
 global s
 assert s.count(a)==1
 s=s.replace(a,b)
edit('def cool():','def cool(target=None):')
edit('for _ in range(240):','for _ in range(360):')
edit('and max(recent[-5:])<=65:return','''and max(recent[-5:])<=65:
   if target is None or energy.getenergy()[7]==target:return''')
edit('    cool()\n    l,x,y=capture(stem+\'a\')\n    if sample(\'start\')>68:raise RuntimeError(\'rebound\')', '''    if i<=0 or i%2==0:target=None
    for attempt in range(3):
     cool(target)
     l,x,y=capture(stem+'a')
     probe=energy.getenergy()
     if probe[2]>68:raise RuntimeError('rebound')
     if (target is None or probe[7]==target) and probe[7] in (1050,1500):
      target=probe[7]
      print('start',probe[0],probe[2],probe[7],probe[8],flush=True)
      break
     print('moved',probe[0],probe[2],probe[7],flush=True)
    else:raise RuntimeError('floor changed during capture')''')
edit("audit.check('monitor-after.json')","audit.check('trial/after.json')")
Path('equal.py').write_text(s)
