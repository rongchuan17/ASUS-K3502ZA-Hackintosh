"""Verify GPU state and measure the visible desktop after load subsides."""
from lib import *
import observe
daily.e=w
save(j/'afterloads.json',session())
save(j/'afterloads-power.json',daily.checked())
time.sleep(8)
observe.observe(j/'settled')
save(j/'end.json',session())
save(j/'end-power.json',daily.checked())
