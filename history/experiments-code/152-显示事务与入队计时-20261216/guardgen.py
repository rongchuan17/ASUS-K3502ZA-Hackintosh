from pathlib import Path
base=next(Path('..').glob('142-*'))
s=(base/'guard.py').read_text()
v='bcs5-ctx2-q5-slot3-gt1-q6'
s=s.replace('builds={',"builds={'"+v+"-q7':'152-*/候选/q7',")
s=s.replace(' runtime=v',''' variant=v
 q7=None
 if v=="bcs5-ctx2-q5-slot3-gt1-q6-q7":
  import decode7
  q7={}
  for name in ('push','display'):
   raw,=re.findall('"xe-q7-'+name+'" = <([0-9a-fA-F]+)>',s)
   q7[name]=decode7.decode(bytes.fromhex(raw),name)
   if q7[name]['end'] and not q7[name]['rows']:issues.append('no recent Q7 '+name)
  v=v[:-3]
 runtime=v''').replace('dict(q6=detail','dict(q7=q7,q6=detail').replace('session=session,variant=v,','session=session,variant=variant,')
Path('guard.py').write_text(s)
s=(base/'simulation.py').read_text().replace("Path('detail.bin')","next(Path('..').glob('142-*/detail.bin'))").replace("Path('live.json')","next(Path('..').glob('142-*/live.json'))").replace(v,v+'-q7').replace('候选/q6','候选/q7')
s=s.replace(" return '\\n'.join(["," return '\\n'.join(['\"xe-q7-'+k+'\" = <'+Path(k+'.bin').read_bytes().hex()+'>' for k in ('push','display')]+[")
s+="\nassert [len(r['q7'][k]['rows']) for k in ('push','display')]==[4096,2048]\nprint('Q7 simulated decode PASS')\n"
Path('simulation.py').write_text(s)
