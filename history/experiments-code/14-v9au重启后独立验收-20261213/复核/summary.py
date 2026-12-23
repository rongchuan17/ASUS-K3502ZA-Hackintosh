from pathlib import Path
import csv,json,statistics as st,math
e=Path(__file__).resolve().parents[1]/'证据'
def load(n):return json.loads((e/(n+'.json')).read_text())
for files,fields in [('edges edges-read draw triangle prefill red black','blit_bad compute_bad'),('mipcheck managed','bad_blit bad_compute'),('graphics resolve','bad bad_alpha'),('dispatch','bad_reductions bad_histogram extra_results bad_arguments')]:
 for name in files.split():
  rows=list(csv.DictReader((e/(name+'.txt')).read_text().splitlines()))
  print(name,len(rows),[sum(int(row[k]) for row in rows) for k in fields.split()])
print('depth',[(row['name'],row['good'],row['pixels'],row['stencil']) for row in load('depth') if row['good']!=row['pixels'] or 'd32s8' in row['flags']])
print('depth pixels',sum(int(row['pixels']) for row in load('depth')))
for name in ['ab-12s-v411','ab-fixed-v411']:
 if not (e/(name+'.json')).exists():continue
 c=load(name);a,b=[c['medians'][k] for k in ['0','1']]
 for k in ['fg_frames','p99_ms','wait_p99','over_pct','sum','heavy','elapsed_ms','bg_per_s','mixed_per_s','over16_pct']:
  if k in a and a[k]:print(k,a[k],b[k],round(100*(b[k]/a[k]-1),2))
 if 'heavy' in a:
  print('timeouts/waits',*[sum(i[k] for i in c['rows'] if i['pace']) for k in ['mq_timeouts','mq_waits']])
 for i in range(0,6,2):
  x,y=sorted(c['rows'][i:i+2],key=lambda r:r['pace'])
  print('pair',i//2+1,[(k,round(100*(y[k]/x[k]-1),2)) for k in ['p99_ms','sum','heavy','elapsed_ms'] if k in x])
for name in ['before','after-base','after-test_v24_mipmap_full','after-video','after-multi','after-ab','after-display','end','final','after-large']:
 if not (e/(name+'.json')).exists():continue
 d=load(name);g=d['gpu'];print(name,d['time'],*[g['xe-'+k] for k in ['rec-resets','gpu-reset-diag-count','fwack-timeouts','wake-epoch','wake-timeout-count','perf-rb-submits-total','perf-rb-submits-vcs0','perf-cs5-submits-total','bcs-cap-complete','bcs-cap-wrongctx']],d['ws'])
