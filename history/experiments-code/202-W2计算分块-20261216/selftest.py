import tempfile,itertools,contextlib,io
from check_tiles import *
with tempfile.TemporaryDirectory(dir='.') as tmp:
 n=tmp+'/example'
 with open(n+'.err','w') as err,open(n+'.txt','w') as txt:
  for i,m in enumerate([0]+[j for order in itertools.permutations(range(3)) for j in order],-1):
   parts=4 if m else 1
   print(i,m,10,20,30,120,130,0,40,40+parts*10,60,100,file=txt)
   for j in range(parts):print('cb',i,j,40+j*10,50+j*10,file=err)
   print('cb',i,4,60,100,file=err)
 with contextlib.redirect_stdout(io.StringIO()):
  analyze(n);detail(n)
  with open(n+'.err','a') as f:print('cb 0 0 40 50',file=f)
  try:detail(n)
  except AssertionError:pass
  else:raise ValueError('duplicate accepted')
print('PASS')
