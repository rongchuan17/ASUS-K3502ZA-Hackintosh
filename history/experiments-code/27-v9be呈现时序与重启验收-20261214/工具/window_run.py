from lib import *
import matched
stop=j/'companion.stop'
check(not stop.exists(),'stop signal exists')
proc=sp.Popen(['/usr/bin/open','-n','-W',str(h/'DisplayCheck.app'),'--args',str(stop)])
try:
 matched.runner()
finally:
 stop.write_text('The comparison has ended. Close the diagnostic window.\n')
 print('companion exit',proc.wait(timeout=12))
