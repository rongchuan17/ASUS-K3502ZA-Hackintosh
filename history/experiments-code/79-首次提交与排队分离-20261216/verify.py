from pathlib import Path
import hashlib,json,subprocess as sp,re,collections,ast
base=next(Path('..').glob('65-*/候选/bcs'))
ctx=Path('候选/ctx')
def inspect(src):
 d=src/'candidate-build';k=next(d.glob('*.kext'));binary=next((k/'Contents/MacOS').iterdir())
 sp.run(['codesign','--verify','--strict','--deep',str(k)],check=True)
 meta=json.loads((d/'result.json').read_text())
 sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
 assert sha(binary)==meta['sha256'] and meta['module_uuid'] in sp.check_output(['dwarfdump','--uuid',binary],text=True)
 m={str(p.relative_to(src/'source')):sha(p) for p in (src/'source').rglob('*') if p.is_file()}
 for f in meta['source_manifests']:assert m==json.loads((d/f).read_text())
 s=(src/'source/kern_gen11.cpp').read_text()
 slots=re.findall(r'pub(?:32|64)\("([^"]+)"',s[s.index('auto pub32 ='):s.index('if (allPublished) diagPublishedOnce')])
 w=collections.Counter(re.findall(r'warning: ([^\\]+)',(d/'log.json').read_text()))
 syms=set(sp.check_output(['nm','-uj',binary],text=True).splitlines())
 print(src,len(m),len(slots),len(syms),meta['warning_count'],meta['module_uuid'])
 return m,slots,w,syms
a,key,w,sym=inspect(base);b,extra,e,syms=inspect(ctx)
assert {x for x in a.keys()|b.keys() if a.get(x)!=b.get(x)}=={'kern_gen11.cpp'}
assert key==extra[:-10] and len(extra)<320 and all(k.startswith('xe-ctx1-') for k in extra[-10:])
print('warning delta',e-w,w-e,'added imports',syms-sym)
assert not e-w and not syms-sym
assert sp.check_output(['/usr/bin/python3','-B','stats.py'])==Path('order-results.log').read_bytes()
for i in range(4):
 n=str(i)+'C'
 bef,aft=[json.loads(Path(n+'-'+k+'.json').read_text()) for k in ['before','after']]
 assert bef['session']==aft['session']=='58355A89-F99D-4D11-8F8D-789A1085E8EA'
 t=Path(n+'-dual.log').read_text()
 assert 'handoffs=3216' in t and 'TIMING invalid=0 compute_start_before_render_end=0' in t
 rows=[list(map(int,l.split()[1:])) for l in t.splitlines() if l.startswith('CMD ')]
 snap=[list(map(int,l.split()[1:])) for l in t.splitlines() if l.startswith('SNAP ')]
 ids=sorted(v[1] for v in snap if v[0]==0)
 diffs=[]
 for j,m,engine,t0,t1,ks,ke,gs,ge,sched,done in rows:
  stamp,gpu=next(v[2:] for v in snap if v[0]==m+1 and v[1]==ids[j])
  diffs.append(abs(stamp-ke))
  assert t0<=t1<=ks<=ke and t0<=gs<=ge<=done
 print(n,'max abs us',max(diffs)/1e3,'delta',*[aft['counters'][k]-bef['counters'][k] for k in ['perf-rb-submits-'+key for key in ('rcs','ccs','bcs')]+['bcs5-count','rcs-q-no-progress']])
print('peaks',[max(ast.literal_eval(l[6:])) for l in Path('order.log').read_text().splitlines() if l.startswith('temps ')])
