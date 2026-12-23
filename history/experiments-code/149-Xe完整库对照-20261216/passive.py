from observed import *
for i in range(3):
 print('temperature',temp(),flush=True)
 check(sys.argv[1]+str(i))
 if i<2:time.sleep(6)
