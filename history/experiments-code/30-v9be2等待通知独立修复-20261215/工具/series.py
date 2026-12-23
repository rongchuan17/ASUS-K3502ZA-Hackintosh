"""Verify identity between workload classes and stop for faults or thermal pressure."""
from context import *
def main():
 check(load(out/'v422-regression/v422_regression.json')['passed']==19,'regression')
 runs=[['suite422'],['enqueue_compare','enqueue_full'],['bench422','drawing','CAAC'],['disjoint','disjoint','CAAC','2400'],['mix422','mixed','ACCA','3200']]
 for args in runs:
  verify(16)
  with (out/(args[0]+'.log')).open('x') as fp:
   print(args,'start',time.time(),flush=True)
   p=sp.run(['/usr/bin/python3','-B','-u',scripts/(args[0]+'.py'),*args[1:]],stdout=fp,stderr=sp.STDOUT)
  print(args,'exit',p.returncode,flush=True)
  check(p.returncode==0,args)
  verify(16)
 save(out/'post-special.json',state())
if __name__=='__main__':main()
