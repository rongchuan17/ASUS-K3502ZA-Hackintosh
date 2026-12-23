from pathlib import Path
import csv,math,statistics,re,sys
e=Path(__file__).resolve().parents[1]/'证据'
def pct(xs,q):return round(sorted(xs)[math.ceil(len(xs)*q)-1],3) if xs else None
def delta(xs):return [(y-x)*1000 for x,y in zip(xs,xs[1:])]
def analyze(file,skip=.5):
 s=file.read_text().splitlines()
 if not any(l.startswith('# n=') for l in s):return
 group=re.search(r'n=(\d+) done=(\d+) handlers=(\d+) nil=0 bg_error=0',next(l for l in s if l.startswith('# n=')))
 a=[{k:float(v) for k,v in d.items()} for d in csv.DictReader(l for l in s if not l.startswith('#'))]
 assert group and len(set(map(int,group.groups())))==1 and int(group[1])==sum(r['submit']>0 for r in a)
 assert all(not r['submit'] or (r['status']==4 and r['callback']>0 and r['completed']>0) for r in a)
 for p in [0,1,2,4,3]:
  rows=[r for r in a if r['phase']==p]
  rows=[r for r in rows if r['tick']>=rows[0]['tick']+skip and r['tick']<=rows[-1]['tick']-.1]
  factor=2 if p in [2,4] or file.stem.startswith('timed') else 1
  eligible=[r for r in rows if r['seq']%factor==0]
  submit=[r for r in rows if r['submit']];shown=[r for r in submit if r['shown']>0]
  cv=delta([r['tick'] for r in rows]);gaps=delta(sorted(r['shown'] for r in shown))
  def q(k,j,v=.95,sample=shown):return pct([(r[k]-r[j])*1000 for r in sample],v)
  yield [file.stem,p,120//factor,len(eligible),len(submit),len(shown),pct(cv,.99),sum(x>12.5 for x in cv),pct(gaps,.99),pct(gaps,1),sum(round(x*.12)>factor for x in gaps),len(gaps),q('shown','tick',.5),q('shown','tick'),q('shown','submit',.5),q('start','tick'),q('drawable','start'),q('completed','submit'),q('shown','completed',.5),q('gpu_end','gpu_start'),sum(r['shown']<=0 for r in submit),*[sum(round(x*.12)==n for x in gaps) for n in range(5)],sum(round(x*.12)>4 for x in gaps),pct(delta([r['submit'] for r in submit]),.99),sum(b['shown']<a['shown'] for a,b in zip(shown,shown[1:]))]
if __name__=='__main__':
 out=csv.writer(sys.stdout,lineterminator='\n')
 out.writerow('run phase hz targets submit presented cv_p99 cv_over12_5 gap_p99 gap_max late gaps tick_show50 tick_show95 commit_show50 main95 next95 complete95 post50 gpu95 zero gap0 gap1 gap2 gap3 gap4 longer submit_gap99 backward'.split())
 for p in sorted([*e.glob('present*.csv'),*e.glob('timed-*.csv')]):
  for row in analyze(p,float(sys.argv[1]) if len(sys.argv)>1 else .5):out.writerow(row)
