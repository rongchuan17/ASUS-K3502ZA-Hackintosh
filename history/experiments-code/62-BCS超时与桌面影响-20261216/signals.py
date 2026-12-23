import sys,json,re,collections
sig=collections.Counter()
for l in sys.stdin:
 try:x=json.loads(l)
 except:continue
 msg=x.get('eventMessage','')
 if not isinstance(msg,str): continue
 m=re.search(r'(?i)timed out fence|WindowServer.{0,20}(not responding|unresponsive|timed out)|hang detected|hang duration|unresponsive client|missed (frame|vsync)|display link timeout|stall detected|transaction timeout|WindowServer.{0,10}hang|hang ended|GPU hang|hang report',msg)
 if not m:continue
 proc=x.get('processImagePath','').split('/')[-1]
 sig[(x['timestamp'][:19],proc,m[0][:42])]+=1
for k,v in sorted(sig.items()):print(*k,v)
