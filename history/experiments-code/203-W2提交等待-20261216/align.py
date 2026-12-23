from activity import *
from coupled import extract
def analyze(path,snapshot):
 d=json.load(open(snapshot));assert not d['issues']
 e=events(path)
 sel=d['q6']['rows']
 ages={t:u for t,u,c,k,done,ch in d['phase']['events'] if done and not ch and k=='rcs' and u<16383}
 groups=collections.defaultdict(list)
 for a,b,c in jobs(e[0]):
  if not sel[0][1]<a<b<sel[-1][1]:continue
  ends=[(t,u if u!=None else ages.get(t)) for _,t,u,h,ch in d['q8'] if not ch and -1<=t-b<=15]
  if len(ends)!=1 or not ends[0][1]:continue
  t,u=ends[0];s=t-u
  choices=[(tier,bit) for _,z,tier,bit,*_ in sel if abs(z-s)<=20]
  if len(choices)!=1:continue
  groups[(c,*choices[0])].append((u,a-s,b-a,t-b))
 for key,r in sorted(groups.items()):
  print(key,len(r),'p50 age,submit-to-I2A,I2A-to-A2I,callback',*[round(median(col),1) for col in zip(*r)],'pre>half',sum(x[1]>x[0]/2 for x in r),'pre>1ms',sum(x[1]>=1000 for x in r))
if __name__=='__main__':analyze(*sys.argv[1:])
