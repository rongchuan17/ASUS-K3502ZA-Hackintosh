from audit import *
tab=[]
for token in ('1A','2B','3B','4A'):
 d=e/'ab419';q=load(d/(token+'.json'))
 path=d/(token+'.csv')
 frames=rows(path);shown=[x for x in frames if x['presented_t']>0]
 dt=[1000*(y['presented_t']-x['presented_t']) for x,y in zip(shown,shown[1:])]
 hits=sum(abs(t-1000/60)<=2.2 for t in dt)
 lag=pct([(x['presented_t']-x['host_t'])*1000 for x in shown],.99)
 check(len(dt)==q['valid_intervals'] and min(dt)>0 and hits==q['hit_2x'] and round(100*hits/1799,2)==q['hit_expected_pct'] and abs(lag-q['host_lag_p99_ms'])<.003,token)
 check(q['worker_csv_sha256']==sha(d/(token+'.worker.csv')) and q['worker_full_coverage'] and q['worker_errors']==q['cb_errs']==0 and q['kernel_health_clean'],token)
 m=q['measurement']
 check(m['health'] and all(w['width']==697 for w in m['window']),token)
 tab.append([token,q['hit_expected_pct'],lag,q['pregpu_p99_ms'],m['rcs'],m['pkg'],m['temp'][2],q['worker_batches']])
print(*tab,sep='\n')
for arm in 'AB':print(arm,[round(st.mean(x[i] for x in tab if x[0].endswith(arm)),3) for i in range(1,8)])
