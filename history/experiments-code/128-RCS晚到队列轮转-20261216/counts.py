import json,glob
keys='q1-peerscan q1-peerqueued q1-peervacant rcs-q-multi-record rcs-q-past-tail rcs-q-no-progress'.split()
for n in 'abcd':
 a,b=[json.load(open(glob.glob('../127-*/'+n+'-'+suffix+'.json')[0]))['counters'] for suffix in ['ready','after']]
 print(n,*[(b[k]-a[k])%2**32 for k in keys])
