import struct,json,sys,subprocess,re
def decode(raw):
 count,*v=struct.unpack('<1032Q',raw)
 now=v.pop()
 rows=[]
 for w in v[6:]:
  if not w:continue
  eng=w&3
  assert eng<3
  age=(w>>16)&16383
  cost=(w>>4)&4095
  assert age>=2000 or cost>=500
  elapsed=(now//1000-(w>>30))%(1<<34)
  if elapsed>60000000:continue
  entry=now//1000-elapsed
  rows.append([entry,age,cost,['rcs','ccs','bcs'][eng],bool(w&4),bool(w&8)])
 return dict(snapshot_ns=now,count=count,calls=v[:3],changed=v[3:6],events=sorted(rows))
if __name__=='__main__':
 if sys.argv[1:]==['test']:
  for now in (100000,2**34+7):
   for age,cost in [(0,500),(2000,0),(16383,4095)]:
    for e in range(3):
     for flag in range(4):
      w=(((now-15)%(2**34))<<30)+(age<<16)+(cost<<4)+(flag<<2)+e
      t=decode(struct.pack('<1032Q',1,*([0]*6),w,*([0]*1023),now*1000))
      assert t['events']==[[now-15,age,cost,['rcs','ccs','bcs'][e],bool(flag&1),bool(flag&2)]]
  print('72 decoder cases PASS')
 else:
  s=subprocess.check_output(['/usr/sbin/ioreg','-lw0'],text=True)
  raw,=re.findall(r'"xe-q3-trace" = <([0-9a-fA-F]+)>',s)
  print(json.dumps(decode(bytes.fromhex(raw))))
