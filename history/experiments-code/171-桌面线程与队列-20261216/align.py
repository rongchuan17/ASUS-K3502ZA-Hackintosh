import re,collections
from intervals import extract
def parse(path):
 frames=[]
 thread=0
 for l in open(path):
  if l.startswith('  Thread '):
   thread+=1
   frames=[]
   continue
  if not thread:continue
  m=re.match(r'^( *)(\*?)(\d+) +(.+?) (\d+)(?:-(\d+))?\s*$',l)
  if m:
   pad,k,n,f,a,b=m.groups()
   d=len(pad)+len(k)
   while frames and frames[-1][0]>=d:frames.pop()
   frames.append((d,k,f,int(a),int(b or a)))
  m=re.fullmatch(r'<(\d{10,})(?:-(\d+))?>',l.strip())
  if m:
   a,b=frames[-1][-2:]
   yield thread,a,b,int(m[1]),int(m[2] or m[1]),tuple(x[2] for x in frames if not x[1]),frames[-1][2],tuple(x[2] for x in frames if x[1])
if __name__=='__main__':
 rows=list(parse('main.spin'))
 main=[r for r in rows if r[0]==1]
 print(len(main),main[0][1],main[-1][2],sum(x[2]+1!=y[1] for x,y in zip(main,main[1:])))
 for gap,*_,t,end in extract('main'):
  print(round(gap),round(t))
  for _,a,b,s,e,f,last,kernel in main:
   if s>end*1000 or e<t*1000:continue
   print(a,b,round(s/1000-t),round(e/1000-t),'run' if '(running)' in last else '-', ' '.join(x.split(' + ')[0][:42] for x in f[-3:]))
