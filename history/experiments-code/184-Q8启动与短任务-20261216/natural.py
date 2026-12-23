from ambient import *
def breakdown(files):
 g=sample(files)
 for a,b in [(0,3500),(3500,4500),(4500,5500),(5500,8333)]:
  h=[r for r in g.values() if a<=r[4]<b]
  if h: print(a,b,len(h),sum(r[0] for r in h),sum(r[0] and r[1]>=8333 for r in h),[st.median(r[j] for r in h) for j in (3,2)])
if __name__=='__main__':
 breakdown(sys.argv[1:])
