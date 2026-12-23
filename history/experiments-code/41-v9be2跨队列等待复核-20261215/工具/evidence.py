from pathlib import Path
import csv,struct,statistics as stat,hashlib,re,json,collections,datetime as dt
w=Path(__file__).resolve().parents[1];root=w.parent;a=w/'证据';t=w/'工具'
old=next(root.glob('40-v9be*'));p=old/'证据';src=next(root.glob('26-v9be系统级*/候选/kernel-v9be2'))
def check(ok,msg):
 if not ok:raise ValueError(msg)
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def dump(name,obj):(a/name).write_text(json.dumps(obj,indent=2)+'\n')
def u(b,o,k):return struct.unpack_from('<'+k,b,o)
def table(name,rows):
 with (a/name).open('w') as f:
  v=csv.DictWriter(f,fieldnames=list(rows[0]));v.writeheader();v.writerows(rows)
def observed():
 for entry in (old/'SHA256SUMS.txt').read_text().splitlines():
  val,name=entry.split('  ',1);check(sha(old/name)==val,name)
 check((a/'boot.txt').read_bytes()==(p/'boot-followup.txt').read_bytes(),'post boot')
 def verify_epoch(path,epoch):
  b=path.read_bytes();check(len(b)==4456 and u(b,0,'5I')==(0x50454b57,3,16,3,256),'ABI')
  r=b[360+256*(epoch-1):];check(u(r,0,'2I')==(epoch,epoch) and u(r,252,'I')==(epoch,),'commit')
  f=u(r,96,'4IQ');v=u(r,120,'Q10I');l=u(r,168,'4IQ');z=u(r,208,'Q10I')
  check(f[3]==epoch==l[3] and u(r,8,'Q')[0]<f[4]<=v[0]<=z[0] and l[4]<=z[0],'epoch')
  return dict(epoch=epoch,count=v[-1],early_cursor=f[0],early_raw=hex(f[1]),early_type=hex(f[2]),early_ns=f[4],timeout=v[0],early_gap_us=(v[0]-f[4])/1000,first_index=v[1],pending_bcs=v[5:10],latest_idx=z[1],late_type=hex(l[2]),late_ns=l[4],late_gap_us=(z[0]-l[4])/1000,late_bcs_mask=u(r,204,'I')[0])
 epochs=[verify_epoch(s/'epoch.bin',3) for s in (p,p/'s1',p/'s2')]
 first=verify_epoch(p/'epoch.bin',1)
 check(all(z['early_ns']==epochs[0]['early_ns'] and z['early_type']=='0x888' and z['early_raw']=='0x3ff801c' and z['first_index']==28 and z['pending_bcs']==(32,1,1142929,1142928,1142928) and z['late_type']=='0x18' and not z['late_bcs_mask'] for z in epochs),'BCS')
 dump('csb.json',dict(prior=first,repeats=epochs))
 b=(p/'trace.bin').read_bytes();h=u(b,0,'8I');check(h[:3]==(0x31535742,1,4096) and h[4:7]==(40,1,31),'freeze')
 raw=[u(b,32+(j-1)%4096*40,'IIQ6I') for j in range(h[3]-4095,h[3]+1)]
 check(all(v[0]==v[-1]==k for k,v in enumerate(raw,h[3]-4095)) and raw[-1][2]==first['timeout'],'commit')
 ev=[z for z in raw if z[1] in [5070,5071] and z[3]==2]
 check(len(ev)%2==0,'pair')
 points=[]
 for x,y in zip(ev[::2],ev[1::2]):
  check(x[1]==5070 and y[1]==5071 and x[4]==y[4] and x[2]<=y[2],'pair')
  check(not points or (points[-1][4]+1)%6==y[4] and points[-1][2]<=x[2],'cursor')
  if y[5]==0x888:check(x[5]==0x3ff801c,'WAIT')
  points.append(y)
 check(points[-1][4]==first['early_cursor'] and hex(points[-1][5])==first['early_type'],'anchor')
 waits=[]
 for j,cur in enumerate(points):
  if cur[5]!=0x888:continue
  nxt=next((z for z in points[j+1:] if z[5]==1),None)
  end=next((z for z in points[j+1:] if z[5]==24),None)
  check(nxt and end and nxt[2]<=end[2],'next')
  waits.append(dict(seq=cur[0],next_start_us=(nxt[2]-cur[2])/1000,next_completion_us=(end[2]-cur[2])/1000,intervening=sum(z[5]==0x888 and cur[2]<z[2]<end[2] for z in points)))
 table('earlier-waits.csv',waits)
 cycles=list(csv.DictReader((p/'cycles.csv').open()));logs=(p/'window.log').read_text()+(p/'after.log').read_text()
 via=[q for q in cycles if q['via32']=='True'];direct=[q for q in cycles if q['via32']=='False']
 for q in via:
  ls=[x for x in logs.splitlines() if x[11:23]==q['start'] and 'kernel[0:'+q['thread']+']' in x]
  check(any('waitForStamp' in x and 'exiting' in x for x in ls) and any('stampIdx=28 type=2 fromWhere=2 waitingOnIdx=32' in x for x in ls),'handover')
 check(len(cycles)==125 and len(via)==18 and all('hardwareErrorEvent(): GPURestartDequeued stampIdx=28' in x for x in logs.splitlines() if 'GPURestartDequeued' in x and 'waitingOnIdx' not in x),'path')
 def group(rows):
  ds=[float(q['delay_ms']) for q in rows];return dict(n=len(rows),threads=collections.Counter(q['thread'] for q in rows),median_ms=stat.median(ds),sum_ms=sum(ds))
 out=dict(via=group(via),direct=group(direct),control_waits=len(waits),control_median_us=stat.median(z['next_completion_us'] for z in waits),control_max_us=max(z['next_completion_us'] for z in waits),gap_us=epochs[0]['early_gap_us'],gap_ratio=epochs[0]['early_gap_us']/max(z['next_completion_us'] for z in waits),anchor_delta_ns=first['early_ns']-points[-1][2])
 dump('summary.json',out);print(out)
if __name__=='__main__':observed()
