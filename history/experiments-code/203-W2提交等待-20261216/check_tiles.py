from pathlib import Path
import sys
from stats import analyze
def detail(name):
 data=[list(map(int,l.split())) for l in open(name+'.txt')]
 assert len(data)==19
 times={}
 for line in open(name+'.err'):
  if line.startswith('cb '):
   i,j,start,end=map(int,line.split()[1:])
   assert (i,j) not in times and start<=end
   times[i,j]=start,end
 assert len(times)==74
 for row in data:
  i,mode,enc,start,ret,rend,end,w,cs,ce,rs,re=row
  n=4 if mode else 1
  assert times[i,0][0]==cs and times[i,n-1][1]==ce and times[i,4]==(rs,re)
  assert all(start<=times[i,j][0]<=times[i,j][1]<=end for j in range(n))
  if i>=0:print(i,mode,'compute finished before render',sum(times[i,j][1]<re for j in range(n)),'render elapsed us',round((re-start)/1000))
if __name__=='__main__':
 analyze(sys.argv[1]);detail(sys.argv[1])
