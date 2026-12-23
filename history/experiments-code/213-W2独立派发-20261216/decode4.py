import struct,collections
names='rcs ccs bcs vcs0 vcs2 vecs'.split()
reasons='none channel channelIndex task stampBuffer stampBase zeroStamp waitRange selfWait switchTimeout idleTimeout'.split()
def decode(raw,phase):
 v=struct.unpack('<642Q',raw)
 now=phase['snapshot_ns']//1000
 faults=[];long={};ambiguous=set()
 for w in v[1:129]:
  if not w:continue
  eng=w&7;reason=(w>>3)&15;epoch=(w>>7)&65535
  if eng>=6 or reason not in range(1,11):raise ValueError('bad fault record')
  age=(now-(w>>23))%(1<<41)
  faults.append([age,names[eng],reasons[reason],epoch])
 for w in v[130:]:
  if not w:continue
  eng=w&3;us=(w>>2)&4194303
  if eng>=3 or us<16383:raise ValueError('bad duration')
  elapsed=(now-(w>>24))%(1<<40)
  if elapsed>60000000 or elapsed>now:continue
  key=(now-elapsed,names[eng])
  if key in long:ambiguous.add(key)
  long[key]=us
 keys=collections.Counter((r[0],r[3]) for r in phase['events'])
 matches=[]
 for t,age,cost,engine,ok,new in phase['events']:
  key=(t,engine)
  if not ok or new or age!=16383 or cost>=4095 or keys[key]!=1 or key in ambiguous:continue
  us=long.get(key)
  if us is not None and us<4194303 and us<=t:matches.append([t,engine,us,cost])
 return dict(faultCount=v[0],longCount=v[129],faultAgeModuloUs=sorted(faults),matches=matches)
if __name__=='__main__':
 for now in [20000000,(1<<40)+5,(1<<41)+5]:
  for eng in range(6):
   for r in range(1,11):
    v=[0]*642
    v[0]=1;v[1]=(((now-20)%(1<<41))<<23)|(65535<<7)|(r<<3)|eng
    p={'snapshot_ns':now*1000,'events':[]}
    raw=lambda:struct.pack('<642Q',*v)
    assert decode(raw(),p)['faultAgeModuloUs']==[[20,names[eng],reasons[r],65535]]
    if eng>=3:continue
    for us in [16383,65536,4194302,4194303]:
     v[129]=1;v[130]=(((now-12)%(1<<40))<<24)|(us<<2)|eng
     row=[now-12,16383,3,names[eng],True,False]
     p['events']=[row]
     assert bool(decode(raw(),p)['matches'])==(us<4194303)
     for j,value in [(1,15555),(2,4095),(4,False),(5,True)]:
      tmp=row.copy();tmp[j]=value;p['events']=[tmp]
      assert not decode(raw(),p)['matches']
     p['events']=[row,row];assert not decode(raw(),p)['matches']
     p['events']=[row];v[131]=v[130];assert not decode(raw(),p)['matches'];v[131]=0
 print('PASS reason, epoch, timestamp wrap, saturation, changed and ambiguous rows')
