from align import *
import subprocess,bisect
path='/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics'
assert 'BA3AA1C0-FE6B-33B3-9D85-73F848394E3D' in subprocess.check_output(['dwarfdump','--uuid',path],text=True)
sym=sorted((int(v[0],16),v[2]) for row in subprocess.check_output(['nm','-n',path],text=True).splitlines() if len(v:=row.split())==3 and v[1] in ('t','T'))
def resolve(x):
 i=int(x.split(' + ')[1].split(')')[0])
 assert int(x.split('[0x')[1].split(']')[0],16)-i==0xffffff7f96d27000
 return sym[bisect.bisect_left(sym,(i,))-1][1].split('EP')[0][:80]
stacks=collections.Counter()
runs=[]
for th,a,b,s,e,f,l,k in parse('main.spin'):
 if th!=1:break
 if not any('IOAccelCommandQueueSubmitCommandBuffers' in x for x in f):continue
 fs=tuple(resolve(x) for x in k if '(AppleIntelTGLGraphics +' in x)
 stacks[fs]+=b-a+1
 if not runs or runs[-1][-1][0]+1!=a:runs.append([])
 runs[-1].append((b,fs[-1] if fs else '-',s,e))
print(len(runs),collections.Counter(len(x) for x in runs))
for x in runs:
 if len(x)>=4:print(x[0][0],round((x[-1][3]-x[0][2])/1e6,2),[v[1] for v in x])
for k,n in stacks.most_common(12):print(n,*k[-3:])
assert sum(stacks.values())==308
for key in ['commitRange','wireEv','prepareEv','BlitUsage']:
 print(key,sum(n for k,n in stacks.items() if key in str(k)))
for big in (True,False):
 z=[r for r in runs if (sum(1 for x in r)>=4)==big]
 print('group',big,len(z))
 for key in ['wireEv','commitRange','BlitUsage']:
  print(key,sum(any(key in v[1] for v in r) for r in z))
