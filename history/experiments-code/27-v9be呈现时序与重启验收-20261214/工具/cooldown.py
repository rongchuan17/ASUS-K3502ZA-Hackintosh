"""Observe two more desktop segments with no test windows or GPU workload."""
from lib import *
import observe
daily.e=w
def capture(name):
 a=daily.checked()
 check(a['mode']==load(w/'be2-native/native-quiet-r1.conditions.json')['start']['mode'],'mode')
 save(j/(name+'.json'),a)
capture('cooldown-start')
for name in ('cooldown-1','cooldown-2'):
 observe.observe(j/name)
capture('cooldown-end')
save(j/'cooldown-final.json',session())
