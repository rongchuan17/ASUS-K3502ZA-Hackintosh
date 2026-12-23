"""No focus actions. Confirm the foreground app category and Codex visibility before starting."""
from daily import *
def main():
 name='ordinary-side'
 with (e/(name+'-focus.log')).open('x') as fp:
  monitor=sp.Popen([str(f/'focus'),'300'],stdout=fp)
  try:
   for i in range(45):
    time.sleep(2)
    events=(e/(name+'-focus.log')).read_text().splitlines()[-5:]
    if len(events)==5 and all(line.endswith(' other') for line in events):
     data=[json.loads(s) for s in sp.check_output([str(f/'meter'),'1'],text=True).splitlines()]
     if not all(row.get('window',{}).get('height',0)>200 for row in data):continue
     if data[-1]['temp']<88:break
   else:raise RuntimeError('No matching stable foreground')
   run(name,['quiet','heavy','heavy','heavy'])
  finally:
   if monitor.poll() is None:monitor.terminate()
   monitor.wait(timeout=4)
if __name__=='__main__':main()
