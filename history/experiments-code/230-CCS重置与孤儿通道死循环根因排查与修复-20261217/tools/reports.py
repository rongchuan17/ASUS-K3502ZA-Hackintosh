from pathlib import Path
import re, csv, hashlib, json
base=Path('/Library/Logs/DiagnosticReports')
rows=[]; details=[]
for p in sorted(base.glob('Kernel_2026-12-1[567]-*.gpuRestart')):
    t=p.read_text()
    def first(expr,default='—'):
        m=re.search(expr,t,re.M)
        return m[1].strip() if m and m[1].strip() else default
    mm={}
    for addr,vals in re.findall(r'^0x([a-f0-9]{8}) +: +((?:0x[0-9a-f]{8} +){7}0x[0-9a-f]{8})',t,re.M):
        for i,v in enumerate(vals.split()): mm[int(addr,16)+4*i]=v
    def reg(a): return mm.get(a,'—')
    stamps={int(i):[int(s,16),int(r,16)] for i,s,r in re.findall(r'^ +(\d+): +(0x\w+) +(0x\w+)',t,re.M)}
    assert len(stamps)==64
    def subset(lo,hi):
        return ','.join(f'{i}({s-r:+})' for i,(s,r) in stamps.items() if lo<=i<hi and s!=r) or '—'
    tt=p.name[12:24]
    summ=dict(re.findall(r'^(\w+) Ring is:[ \t]+(.+)',t,re.M))
    hung='+'.join(k for k,v in summ.items() if 'Appears hung' in v) or '—'
    head,tail=[int(first(r'^  RING_'+a+r' += (0x\w+)'),16) for a in ('HEAD','TAIL')]
    block=t.split('Dumping RCS ring buffer contents:')[-1].split('Aublist command line:')[0] if 'Dumping RCS ring buffer contents:' in t else ''
    ring={int(i,16):v for i,v in re.findall(r'^(0x\w+) : (0x\w+)',block,re.M)}
    r=dict(time=tt,app=first(r'^Application:(.*)'),sig=first(r'^Signature: +(\d+)'),hung=hung,
           R=subset(0,24),C=subset(24,32),B=subset(32,36),other=subset(36,64),
           head=hex(head),tail=hex(tail),delta=(tail&0x1ffffc)-(head&0x1ffffc),
           headMinus4=ring.get((head&0x1ffffc)-4,'—'),ringContainsIPEHR=reg(0x2068) in ring.values() if ring else '—',
           context=first(r'Processing hang for hardware context ID\[(\d+)\]'),current=first(r'CurrentContextID +: (\d+)'),
           active=' / '.join(first('ExecList'+str(i)+r'Active +: (\w+)') for i in range(2)),
           reason=first(r'LastContextSwitchReason\((0x\w+)\)'),RCU_MODE=reg(0x14800))
    for engine,off in [('R',0x2000),('C',0x1a000),('B',0x22000)]:
        for field,n in [('IPEHR',0x68),('INSTDONE',0x6c),('ACTHD',0x74),('EL',0x234),('ELhi',0x238),('EMR',0xb4),('EIR',0xb0),('ESR',0xb8),('HWS',0x80),('CSFLFSM',0x200)]:
            r[engine+field]=reg(off+n)
    assert r['RIPEHR']!='—' and r['RHWS']!='—'
    r['sha256']=hashlib.sha256(p.read_bytes()).hexdigest()
    rows.append(r);details.append(dict(**r,file=p.name,stamps=stamps,summary=summ,ring=ring))
assert len(rows)==len({r['sha256'] for r in rows})==13
with open('evidence/reports.csv','w') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
Path('evidence/reports.json').write_text(json.dumps(details,indent=2))
for r in rows: print(*(r[k] for k in 'time app sig hung R C B other delta headMinus4 RIPEHR RINSTDONE RACTHD REL RELhi active reason BIPEHR BINSTDONE'.split()))
for k in 'RCU_MODE RHWS CHWS BHWS REMR REIR RESR BEMR BEIR BESR'.split():print(k,{r[k] for r in rows})
