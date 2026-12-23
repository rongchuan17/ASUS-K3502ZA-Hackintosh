from pathlib import Path
s=Path('stage_stats.py').read_text().replace('2?C.ws','4?C.ws')
s=s[:s.index(' order=')]+''' tag=int(re.search('EARLY (.+)',l)[1]);assert tag==(int(n[:-1])%4 in (1,2))
 start=stamps[152];end=max(t[-1] for t in x)/1e9
 assert start<=min(row[0] for row in x)/1e9
 assert (max(row[0] for row in x[::200])/1e9<stamps[191])==tag
 for phase,lo,hi in [('launch',start-.05,start+.20),('full',start-.05,end+.1)]:
'''+s[s.index('  assert r[0]'):]
s=s.replace('  lo,hi=start-.05,start+.2','').replace('stamps[301]','start').replace("n,tag,'wave", "n,tag,phase,'wave")
s=s.replace('  if reads:print', '  if phase=="full":print("detail",n,round(1600/(end-start)),len(y)-1,sum(v[5]-u[5]>.0125 for u,v in zip(y,y[1:])),sum(v[5]-u[5]>.0251 for u,v in zip(y,y[1:])))\n  if reads:print')
Path('early_stats.py').write_text(s)
