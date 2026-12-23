from evidence import *
def run():
 cap=Path.home()/'Library/Application Support/K3502ZAWakeSourceDiagnostics/captures'
 seen={};rate=collections.Counter();unique=set();sessions=set();rows=[]
 for f in sorted(cap.glob('*/asus-bcs-wake-source-v1.bin')):
  rate['read']+=1
  b=f.read_bytes()
  if len(b)!=163872:continue
  h=u(b,0,'8I')
  if h[:3]!=(0x31535742,1,4096) or h[4]!=40 or h[3]<2 or h[5] not in (0,1):continue
  ev=[u(b,32+(j-1)%4096*40,'IIQ6I') for j in range(max(1,h[3]-4095),h[3]+1)]
  if not any(x[1]==5071 and x[3]==2 for x in ev):continue
  rate['BCS']+=1
  if not (f.parent/'SHA256SUMS.txt').is_file():rate['missing_manifest']+=1;continue
  m={s.split('  ',1)[1]:s.split('  ',1)[0] for s in (f.parent/'SHA256SUMS.txt').read_text().splitlines()}
  j=f.parent/'summary.json'
  for file in (j,f):check(sha(file)==m[file.name],'manifest')
  meta=json.loads(j.read_text())['system'];check(meta['exit_code']==0,'boot')
  boot=meta['stdout'].splitlines()[0].split()[-1]
  if (boot,sha(f)) in unique:rate['duplicates']+=1;continue
  unique.add((boot,sha(f)))
  if not all(v[0]==v[-1]==n for n,v in enumerate(ev,max(1,h[3]-4095))):rate['torn']+=1;continue
  events=[v for v in ev if v[1]==5071 and v[3]==2]
  if not all(y[4]==(x[4]+1)%6 and x[2]<=y[2] for x,y in zip(events,events[1:])):rate['gaps']+=1;continue
  rate['used']+=1;sessions.add(boot)
  for k,v in enumerate(events):
   if v[5]!=0x888:continue
   end=next((z for z in events[k+1:] if z[5]==24),None)
   if end is None:rate['cut']+=1;continue
   key=(boot,v[0]);d=(end[2]-v[2])/1000
   if key in seen:
    check(seen[key]==d,'overlap');rate['overlap']+=1;continue
   seen[key]=d
   rows.append(dict(capture=f.parent.name[:15],session=boot[:8],seq=v[0],end=end[0],us=d,frozen=h[5],sha256=sha(f)))
 check(len(rows)>0,'observations')
 table('controls.csv',rows);result=dict(counts=rate,sessions=len(sessions))
 for i,name in enumerate(('open','frozen')):
  ds=sorted(r['us'] for r in rows if r['frozen']==i)
  if ds:result[name]=dict(n=len(ds),median=stat.median(ds),p99=ds[(len(ds)*99-1)//100],maximum=max(ds),at_least_11010=sum(v>=11010.187 for v in ds))
 print(result);dump('controls.json',result)
if __name__=='__main__':run()
