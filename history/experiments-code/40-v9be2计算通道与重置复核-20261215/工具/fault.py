"""Validate the frozen data and internal sequence numbers. No live sampling."""
from pathlib import Path
import struct,json,re,hashlib,csv,statistics as stat,collections,datetime as dt
w=Path(__file__).resolve().parents[1];a=w/'证据';src=next(w.parent.glob('26-v9be系统级*/候选/kernel-v9be2'))
prior=next(w.parent.glob('39-v9be2队列*/证据'))
def check(ok,msg):
 if not ok:raise ValueError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,x):(a/name).write_text(json.dumps(x,indent=2)+'\n')
def tab(name,rows):
 with (a/name).open('w') as f:
  wr=csv.DictWriter(f,fieldnames=list(rows[0]));wr.writeheader();wr.writerows(rows)
def get(b,n,fmt):return struct.unpack_from('<'+fmt,b,n)
def items(name,magic,n,capacity):
 b=(a/(name+'.bin')).read_bytes();h=get(b,0,'8I')
 check(h[:3]==(magic,1,capacity) and h[4]==n and len(b)==32+n*capacity,name)
 return h,[b[32+j*n:32+(j+1)*n] for j in range(capacity)]
def analyze():
 check((a/'boot.txt').read_bytes()==(prior/'boot.txt').read_bytes(),'boot')
 inc=json.loads((prior/'incident.json').read_text());report=prior/'125421.gpuRestart'
 check(inc['sha256']==sha(report) and 'context ID[132]' in report.read_text(),'report')
 h,recs=items('timeout',0x31474955,352,8);check(h[3]==8 and h[5]==0,'UI')
 rows=[];active=[]
 for i,x in enumerate(recs):
  seq,ch=get(x,0,'2I');res,calls,end=get(x,336,'QII')
  p,q=[get(x,n,'6Q8I') for n in (8,88)];v=get(x,168,'9Q4I');active.append(v)
  f,s=[get(x,n,'3Q4I') for n in (256,296)]
  check(seq==end==i+1 and p[0]<q[0] and p[6]&q[6]&15==15,'seq')
  check(p[2:6]==q[2:6]==get(recs[0],8,'6Q8I')[2:6] and v[0]==p[4] and v[1]==active[0][1],'machine')
  check(v[9:11]==(3,1) and v[12]==1 and calls==1 and p[10:13]==q[10:13] and p[13]==q[13]==1,'valid')
  if i==0:
   check(f[3:]==(7,132,31,31) and ch==31 and res and p[10:12]==(inc['submitted'],inc['returned']),'31')
  else:
   check(ch==28 and not res and not any([f[0],s[0],*v[4:8]]) and p[10:13]==(24574,24573,24573),'28')
  rows.append(dict(seq=seq,index=ch,entry_ns=p[0],exit_ns=q[0],duration_ms=(q[0]-p[0])/1e6,sent=p[10],gpu=p[11],cache=p[12],progress=v[8],bank=v[11],occupied=''.join(str(int(bool(y))) for y in v[4:8]),active_id=f[4] if f[0] else None,second_present=bool(s[0]),returns_context=bool(res),progress_result=q[13]==2))
 tab('timeouts.csv',rows)
 h,rs=items('reset',0x31525047,384,8);r=rs[0];z=get(r,0,'10I2Q')
 check(h[3]==1 and z[:3]==(1,1,0) and get(r,376,'I')[0]==1 and rows[0]['exit_ns']<z[10]<z[11]<rows[1]['entry_ns'],'reset')
 stages={};sn=[]
 for i,k in enumerate(('own_before','sib_before','own_after_orig','sib_after_orig','sib_after_replay')):
  y=get(r,56+64*i,'4I6Q');sn.append(y);check(y[0]==1,'streamer')
  stages[k]=dict(bank=y[1],csb_head=y[2],flag=y[3],occupied=list(map(bool,y[5:9])),progress=y[9])
 check(sn[0][4]==sn[2][4]==active[0][1] and sn[0][5]==sn[2][5]==active[0][4]!=0,'item')
 check(z[3:5]==(77,45) and z[6] not in (0,0xffffffff) and z[7]==0,'flags')
 info=dict(flags=hex(z[3]),did=hex(z[4]),exDid=hex(z[5]),own_extra_call=bool(z[3]&64),sibling_extra_call=bool(z[4]&16),same_nonzero_slot_at_active_before_after=True,begin=z[10],end=z[11],duration_us=(z[11]-z[10])/1000,stages=stages)
 save('reset.json',info)
 header,rs=items('trace',0x31535742,40,4096);seq=header[3];ev=[]
 check(header[5:7]==(1,31),'not frozen')
 for i in range(seq-4095,seq+1):
  e=get(rs[(i-1)%4096],0,'IIQ6I');check(e[0]==e[-1]==i and e[2]>0,'torn');ev.append(e)
 end=ev[-1];check(end[1:7]==(9000,rows[0]['entry_ns'],1,31,45813,45794),'freeze')
 data={};pairs=[]
 for eng in range(4):
  stream=[e for e in ev if e[3]==eng and e[1] in (5070,5071)]
  check(len(stream)%2==0 and stream,'even')
  events=[];times=[];matched=0
  for x,y in zip(stream[::2],stream[1::2]):
   check((x[1],y[1])==(5070,5071) and x[4]==y[4] and x[2]<=y[2]<=end[2],'pair')
   if events:check(y[2]>=events[-1][2] and y[4]==(events[-1][4]+1)%6,'cursor')
   events.append(y)
   cid=(x[5]>>15)&2047 if y[5]==1 else (y[6]>>5)&2047 if y[5]==24 else None
   pairs.append(dict(engine=eng,seq=y[0],cursor=y[4],type=hex(y[5]),candidate_id=cid,ms_before_freeze=(end[2]-y[2])/1e6))
   if len(events)>1 and events[-2][5]==1 and y[5]==24:
    times.append((y[2]-events[-2][2])/1e6);matched+=cid==pairs[-2]['candidate_id']
  data[eng]=dict(events=len(events),starts=sum(y[5]==1 for y in events),completions=sum(y[5]==24 for y in events),paired=len(times),matched=matched,median_ms=stat.median(times),max_ms=max(times),last=pairs[-1])
 check(data[1]['last']['candidate_id']==132 and data[1]['matched']==data[1]['paired'],'ctx')
 tab('events.csv',sorted(pairs,key=lambda z:z['seq']));save('trace.json',data);print(data[1]);print('reset',info['duration_us'])
if __name__=='__main__':analyze()
