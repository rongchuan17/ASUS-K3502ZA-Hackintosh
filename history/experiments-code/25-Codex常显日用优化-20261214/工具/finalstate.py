from daily import *
q=checked()
q['fan']=json.loads(sp.check_output(['/usr/local/bin/asusfan','snapshot']))
save(e/'end-state.json',q)
print(q['hz'],q['mode'],q['thermal']['temp'],q['fan']['CurrentMode'],q['fan']['LeaseActive'])
import finalcheck
