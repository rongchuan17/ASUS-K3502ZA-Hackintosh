from observed import *
import guard,struct,collections
s=guard.read('/usr/sbin/ioreg','-lw0')
def raw(k):
 v,=re.findall('"xe-'+k+'-trace" = <([0-9a-fA-F]+)>',s)
 return bytes.fromhex(v)
buf=raw('q4');q3=raw('q3')
with open('q4.bin','xb') as f:f.write(buf)
with open('q3.bin','xb') as f:f.write(q3)
