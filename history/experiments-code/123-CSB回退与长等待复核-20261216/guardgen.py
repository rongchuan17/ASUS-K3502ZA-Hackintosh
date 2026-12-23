from pathlib import Path
s=next(Path('..').glob('120-*/extended.py')).read_text().replace('builds={',"builds={'bcs5-ctx2-q4-slot3':'123-*/候选/q4',").replace("if variant=='bcs5-ctx2-q3-slot3':","if variant in ('bcs5-ctx2-q3-slot3','bcs5-ctx2-q4-slot3'):")
s=s.replace(" issues+=health(d,v)",''' import decode4
 rare=None
 if v=='bcs5-ctx2-q4-slot3':
  raw,=re.findall('"xe-q4-trace" = <([0-9a-fA-F]+)>',s)
  rare=decode4.decode(bytes.fromhex(raw),phase)
 issues+=health(d,v)''').replace('dict(trace=trace,phase=phase','dict(rare=rare,trace=trace,phase=phase')
Path('q4guard.py').write_text(s)
