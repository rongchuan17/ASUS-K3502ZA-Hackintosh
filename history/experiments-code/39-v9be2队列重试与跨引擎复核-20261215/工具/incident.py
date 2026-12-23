from prepare import *
from datetime import datetime,timezone,timedelta
import re,csv
directory=Path('/Library/Logs/DiagnosticReports')
tz=timezone(timedelta(hours=8))
def local(ts):return datetime.fromtimestamp(ts,tz).isoformat(timespec='milliseconds')
def reports():
 source=prev/'证据/reports.csv'
 existing=list(csv.DictReader(source.read_text().splitlines()))
 check(len(existing)==19 and len({z['hash'] for z in existing})==19,'prior')
 f=a/'125421.gpuRestart';s=f.read_text()
 check(sha(f)=='2c51ae6e8142521d37f1b0a1e2b324470a99c3fe9a2524a8c28ade54a95996a4','new report')
 check('Application:         mediaanalysisd' in s and re.search(r'(?m)^Signature:\s+1000$',s),'identity')
 check('Details for Hung/Stuck ring: CCS' in s and 'hardware context ID[132]' in s,'CCS context')
 busy={int(i):(int(x,16),int(y,16)) for i,x,y in re.findall(r'(?m)^ *(\d+):\s+(0x\w+)\s+(0x\w+) <- BUSY',s)}
 check(sorted(busy)==[31,60] and busy[31]==(45813,45794),'stamps')
 check(s.count('NOT enabled - idle')==6 and 'Data could be unreliable!' in s,'ring caveat')
 lines=(a/'followup.log').read_text().splitlines()
 filtered=[z for z in lines if re.match('^2026-12-15 12:',z)]
 def one(token):
  z,=[l for l in filtered if token in l]
  return datetime.strptime(z[:23],'%Y-%m-%d %H:%M:%S.%f').replace(tzinfo=tz)
 tags=['hardware error on channel 31','GPURestartSignaled stampIdx=31','GPURestartEnqueued stampIdx=31','GPURestartDequeued stampIdx=31','GPURestartBegin stampIdx=31','GPURestartEnd stampIdx=31','command buffer was aborted','Clean slate for app[mediaanalysisd]']
 ts=[one(x) for x in tags]
 check(ts==sorted(ts) and ts[5]==ts[6] and any('mediaanalysisd[' in x and 'command buffer was aborted' in x for x in filtered),'order')
 check(not any('GPURestartSkipped' in x or 'no channel associated' in x for x in filtered),'loop')
 check((a/'boot.txt').read_text().splitlines()[0]==(next(ws.glob('34-v9be2*'))/'证据/boot.txt').read_text().splitlines()[0],'session')
 for j,x in enumerate(tags[:6]):
  check(any(x in z and ts[j].strftime('%H:%M:%S.%f')[:-3] in z for z in (a/'incident.log').read_text().splitlines()),'query agreement')
 timings={name:local((a/name).stat().st_birthtime) for name in ('repeat.cpp','repeat.csv')}
 check(ts[0].timestamp()<(a/'repeat.cpp').stat().st_birthtime<(a/'repeat.csv').stat().st_birthtime,'files')
 priorccs=[z for z in existing if z['ccs']]
 check(len(priorccs)==4 and all(y['signature']=='803' for y in priorccs),'old CCS')
 out=dict(boot=(a/'boot.txt').read_text().splitlines()[0].split()[-1][:8],time={x:y.isoformat(timespec='milliseconds') for x,y in zip(tags,ts)},latency_ms=[round((ts[i]-ts[0]).total_seconds()*1e3,3) for i in [4,5]],reset_ms=round((ts[5]-ts[4]).total_seconds()*1000,3),signature=1000,channel=31,submitted=busy[31][0],returned=busy[31][1],gap=busy[31][0]-busy[31][1],files_created=timings,sha256=sha(f),cohort=20,ccs_pending=5,ccs_pending_803=4)
 (a/'incident.json').write_text(json.dumps(out,indent=2));print(out)
if __name__=='__main__':reports()
