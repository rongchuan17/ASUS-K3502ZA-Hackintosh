from evidence import *
def run(folder):
 for row in (folder/'SHA256SUMS.txt').read_text().splitlines():
  h,k=row.split('  ',1);check(sha(folder/k)==h,k)
 for key in ['start','end']:
  check(u((folder/(key+'.bin')).read_bytes(),0,'12I')[7]==0,'unexpected timeout')
 for key in ['timeout','reset']:check(u((folder/(key+'.bin')).read_bytes(),0,'8I')[3]==0,'new fault')
 def events(key,cap):
  b=(folder/(key+'.bin')).read_bytes();h=u(b,0,'8I')
  check(h[:3]==(0x31535742,1,cap) and h[4:6]==(40,0) and h[3]>=cap,'event ABI')
  xs=[]
  for i in range(h[3]-cap+1,h[3]+1):
   v=u(b,32+(i-1)%cap*40,'IIQ6I');check(v[0]==i==v[-1],'event endpoints');xs.append(v)
  return xs
 recent=events('recent',1024);tr=events('trace',4096)
 b=(folder/'batch.bin').read_bytes();h=u(b,0,'12I')
 check(h[:3]==(0x39424342,2,64) and h[4:6]==(344,0) and h[8]==0,'batch')
 rows=[]
 for seq in range(h[3]-63,h[3]+1):
  r=u(b,48+(seq-1)%64*344,'IIQ4IQ8IQII')
  check(r[0]==seq==r[17] and not r[1] and r[4:6]==(32,6) and r[8]*4==r[9] and r[15] and r[2]<=r[16],'batch seq')
  pre=[z for z in tr if z[1]==1030 and z[4]==r[4] and z[6]==r[3] and z[2]<=r[2]]
  post=[z for z in tr if z[1]==1033 and z[4]==r[4] and z[6]==r[3] and z[2]>=r[16]]
  linked=len(pre)==len(post)==1 and pre[0][5]==r[10]==r[11]
  rows.append(dict(seq=seq,stamp=r[3],capture_ns=r[16]-r[2],linked=linked,words=r[8]))
 tab='live-batches.csv';table(tab,rows)
 z=[x for x in tr if x[1]==5071]
 waits=[]
 for eng in [0,2]:
  part=[x for x in z if x[3]==eng]
  check(all(x[2]<=y[2] and y[4]==(x[4]+1)%6 for x,y in zip(part,part[1:])),'cursor')
 for k,x in enumerate(z):
  if x[3]!=2 or x[5]!=0x888:continue
  rest=z[k+1:]
  nxt=next((y for y in rest if y[3]==2 and y[5]==1),None)
  end=next((y for y in rest if y[3]==2 and y[5]==24),None)
  if not nxt or not end:continue
  check(x[2]<=nxt[2]<=end[2],'time')
  render=[y for y in rest if y[3]==0 and y[5]==24 and x[2]<y[2]<nxt[2]]
  waits.append(dict(seq=x[0],next_us=(nxt[2]-x[2])/1000,completion_us=(end[2]-x[2])/1000,render_ends_before_start=len(render)))
 table('live-waits.csv',waits)
 result=dict(events=len(tr),interval_ms=(tr[-1][2]-tr[0][2])/1e6,counts=dict(collections.Counter(str(x[3])+'-'+hex(x[5]) for x in z)),waits=len(waits),with_intervening_render=sum(bool(x['render_ends_before_start']) for x in waits),max_completion_us=max(x['completion_us'] for x in waits),median_completion_us=stat.median(x['completion_us'] for x in waits),batch_matches=sum(x['linked'] for x in rows),median_capture_ns=stat.median(x['capture_ns'] for x in rows),last=rows[-1]['stamp'],crosscheck=sum(any(q[1:8]==x[1:8] for q in tr) for x in recent if x[1]==5071))
 print(result);dump('live.json',result)
if __name__=='__main__':run(next(a.glob('cross-*')))
