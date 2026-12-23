from activity import *
p=sys.argv[1]
e=events(p+'.bin')
print('engines',[(j,len(e[j])) for j in (0,1,2)])
for l in open(p+'.txt'):
 i,m,enc,start,ret,rend,end,w,cs,ce,rs,re=map(int,l.split())
 print(i,m,'host us',round((rend-start)/1000),round((end-start)/1000),end=' ')
 for j in (0,1,2):
  print(j,[(c,round(x-start/1000),round(y-start/1000)) for x,y,c in jobs(e[j]) if start/1000<=x<y<=end/1000],end=' ')
 print()
