from fault import *
def snap(p):
 e=(p/'epoch.bin').read_bytes();o=(p/'orphan.bin').read_bytes()
 check(len(o)==328 and get(o,0,'II')==(0x5343434f,2),'orphan')
 check(len(e)==4456 and get(e,0,'5I')==(0x50454b57,3,16,3,256),'epoch')
 h=get(e,0,'12I');z=get(e,288,'6I2Q7I')
 check(h[7]==h[9]==z[1]==z[-1] and not any((h[8],h[10],h[11])),'sequence')
 epochs=[]
 for j in range(3):
  r=e[360+256*j:];b=get(r,0,'2I2Q4IQ');f=get(r,120,'Q10I');l=get(r,208,'Q10I')
  check(b[0]==b[1]==l[-1]==j+1 and b[2]<b[3] and b[5]==2 and b[6]==0,'wake')
  epochs.append(dict(epoch=j+1,prev=b[4],target=b[5],start=b[2],end=b[3],release=b[8],first=f[:5],first_bcs=f[5:10],latest=l[:5],last_bcs=l[5:9],count=f[-1]))
 check(epochs[0]['count']==1 and epochs[1]['count']==0 and f[-1]==z[1]-1,'epoch counts')
 check(f[1:5]==l[1:5]==z[2:6]==(28,24574,24573,24573) and f[5:9]==(32,1,1142929,1142928),'stamp')
 post=get(o,40+24*4,'Q4I')
 check(post[1:3]==(24573,24574) and f[0]<post[0]<=l[0] and get(o,0,'4I')[-1]==0,'readback')
 return dict(epochs=epochs,after28_ns=post[0],first_since_start_s=(f[0]-b[2])/1e9,first_since_end_s=(f[0]-b[3])/1e9,first_since_release_s=(f[0]-b[8])/1e9,last_entry_gap_s=(l[0]-f[0])/1e9)
def convert(x):return dt.datetime.strptime(x[:23],'%Y-%m-%d %H:%M:%S.%f')
def process():
 sn=[snap(p) for p in [a,a/'s1',a/'s2']]
 check(len(set(y['epochs'][2]['first'][0] for y in sn))==1,'same wake')
 save('epochs.json',sn)
 obs=[]
 for k in ['s1','s2']:
  lines=(a/k/'counters.txt').read_text().splitlines()
  check(lines[0]==(a/'boot.txt').read_text().splitlines()[0],'boot')
  obs.append({x.split(':')[0].split('.')[-1]:int(x.split()[-1]) for x in lines[1:]})
 delta={key:obs[1][key]-obs[0][key] for key in obs[0]}
 events=[];openrow=None;prev=None;waiting=[];first=True
 for f in ['window.log','after.log']:
  for line in (a/f).read_text().splitlines():
   if not line.startswith('2026-12-15 ') or '13:13:19.' in line:continue
   time=convert(line);tid=re.search(r'kernel\[0:(\w+)\]',line)[1]
   if 'waitForStamp' in line:waiting.append((time,tid));continue
   if 'GPURestartDequeued' in line:
    check(openrow is None and 'stampIdx=28 ' in line,'overlap')
    via='waitingOnIdx=32' in line
    if via:check(waiting and (time,tid)==waiting[-1],'wait pairing')
    openrow=dict(n=len(events)+1,start=line[11:23],thread=tid,via32=via,dt_ms=(time-prev).total_seconds()*1000 if prev else None);t=time
   elif 'GPURestartSkipped' in line:
    check(openrow and openrow['thread']==tid and 'stampIdx=28 ' in line and 'skip' not in openrow,'skip')
    openrow.update(skip=line[11:23],delay_ms=round((time-t).total_seconds()*1000,3));prev=time
   elif 'no channel associated' in line:
    check(openrow and openrow['thread']==tid and 'stamp_idx 28 ' in line and 0<=(time-prev).total_seconds()<=0.003,'unassociated')
    events.append(openrow);openrow=None
   else:raise ValueError(line)
 check(not openrow and len(waiting)==sum(x['via32'] for x in events),'count')
 times=[x['delay_ms'] for x in events];span=(prev-dt.datetime.strptime('2026-12-15 '+events[0]['start'],'%Y-%m-%d %H:%M:%S.%f')).total_seconds()
 check(sum(e['start']<='13:09:20.401' for e in events)==sn[-1]['epochs'][-1]['count'],'counter')
 rows=list(csv.DictReader((a/'timeouts.csv').open()))
 check(all(abs(float(row['duration_ms'])-ev['delay_ms'])<4 for row,ev in zip(rows[1:],events)),'native duration')
 check(int(rows[1]['entry_ns'])==sn[-1]['epochs'][-1]['first'][0],'first')
 tab('cycles.csv',events)
 m=dict(count=len(times),first=events[0]['start'],last=events[-1]['skip'],seconds=span,total_delay_s=sum(times)/1000,window_fraction=sum(times)/1000/span,median_ms=stat.median(times),range_ms=[min(times),max(times)],median_gap_ms=stat.median(x['dt_ms'] for x in events[1:]),via32=len(waiting),delta=delta)
 save('window.json',m);print(m);print(sn[-1]['first_since_start_s'],sn[-1]['first_since_end_s'],sn[-1]['first_since_release_s'])
if __name__=='__main__':process()
