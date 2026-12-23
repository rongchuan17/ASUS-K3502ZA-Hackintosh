import struct
def match(raw,q):
 v=struct.unpack('<2050Q',raw)
 begin,end=v[0],v[-1]
 if end<begin or begin<q['end']:raise ValueError('Q5/Q6 order mismatch')
 rows=[]
 for i,t,tier,bit,*_ in q['rows']:
  if not max(0,end-2048)<=i<begin:continue
  word=v[1+i%2048]
  if not word or word>>32!=(i+1)&0xffffffff:continue
  state=word&65535;elapsed=(word>>16)&65535
  if state&2048 or (state&48 and not state&8) or (state&1024 and not state&512):continue
  if tier==0 and bit==1 and not state&512:continue
  if not state&1:reason='unmarked'
  elif state&2:reason='waiting'
  elif state&4:reason='throttled'
  elif state&1024:reason='no_el'
  elif state&512:reason='attempt'
  elif state&256:reason='skipped'
  elif state&128:reason='empty'
  elif state&64:reason='no_channel'
  elif state>>12==0:reason='no_credit_unprobed'
  else:reason='unprobed'
  rows.append([i,t,tier,bit,reason,state,elapsed if elapsed<65535 else None])
 return dict(begin=begin,end=end,rows=rows,excluded=len(q['rows'])-len(rows))
