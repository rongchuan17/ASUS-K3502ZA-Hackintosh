"""Validate archived measurements and the report without running the benchmark."""
from pathlib import Path
import re,hashlib,json,csv,struct,collections,subprocess
p=Path(__file__).resolve().parents[1]
def read(name):
    with (p/'分析'/(name+'.csv')).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def sha(file):return hashlib.sha256(file.read_bytes()).hexdigest()
def matchreport():
    links=re.findall(r'\]\(([^)]+)\)',(p/'报告.md').read_text())
    for t in links:assert (p/t).exists(),t
    print('Local references',len(links))
def confirm():
    data=json.loads((p/'分析/summary.json').read_text())
    allpairs={}
    for arm in 'ABC':
        r=[t for t in read('compare') if t['v']==arm and t['scope']=='completed']
        rows={t['metric']:t for t in r}
        commit=rows['commit'];step=rows['start_to_start']
        total=next(t for t in data['totals'] if t['v']==arm)
        assert int(commit['n'])==total['checked'] and float(commit['maximum'])==total['maximum']
        assert int(commit['ge50'])==total['ge50']==0 and int(rows['after3']['ge50'])==0
        assert int(step['ge50'])==sum(t['v']==arm for t in read('slow-steps'))
        allpairs[arm]=int(commit['n'])
    print('Single commit counts',allpairs,sum(allpairs.values()))
    intervals=read('slow-steps')
    assert len(intervals)==89 and len(read('overlap'))==25
    assert all(abs(sum(float(t[k]) for k in ['render_commit_ms','encode_gap_ms','compute_commit_ms','after_return_ms'])-float(t['start_to_start_ms']))<1e-6 for t in intervals)
    print('Step ordinal (zero-based)',collections.Counter(t['k'] for t in intervals))
    assert sum(t['n'] for t in data['frames'])==7200
    assert len([t for t in read('slow-frames') if float(t['interval_ms'])>=50])==1
    print('Frame hit counts',[t['hits'] for t in data['frames']])
    for t in data['health']:
        assert t['cycles']==30 and t['pixels']==23095296 and t['wrong']==t['idle_nonzero']==0
        assert '0 leaks for 0 total leaked bytes.' in (p/'证据'/('early-'+t['v']+'.txt')).read_text()
    incident=json.loads(subprocess.check_output(['/usr/bin/python3',p/'工具/fault.py']))
    assert incident==json.loads((p/'证据/现场/incident.json').read_text())
    assert sha(p/'证据/现场/201347.gpuRestart')==incident['restart']['sha256']
    print('Fault channel',incident['cross']['channel'],'waiting for',incident['cross']['before']['lanes']['32']['target'],'application',incident['restart']['Application'])
    scans=read('retention_scans');table=read('retention_summary')
    assert len(scans)==15 and not sum(int(x['leaks']) for x in scans)
    assert len(table)==5 and len(read('retention_monitor'))==302
    assert len(read('retention'))==3*(4*300+3)+2*(600+96+3)
    for r in table:
        assert int(r['cycles'])==300 and float(r['elapsed_s'])>=1800 and int(r['baseline_bytes'])==int(r['end_gpu'])==524288
        assert not any(int(r[k]) for k in ['idle_gpu_diff','weak_nonzero','late_gpu_diff'])
    print('Allocation-only timing (s)',[x['elapsed_s'] for x in table])
    print('Weak references, idle GPU allocation, scans OK')
if __name__=='__main__':confirm();matchreport()
