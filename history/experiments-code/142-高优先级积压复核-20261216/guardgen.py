from pathlib import Path
s=next(Path('..').glob('135-*/guard.py')).read_text()
base='bcs5-ctx2-q5-slot3-gt1'
q=base+'-q6'
s=s.replace("builds={","builds={'"+q+"':'142-*/候选/q6',")
s=s.replace('def health(d,variant):','def health(d,variant):\n if variant=="'+q+'":return health(d,"'+base+'")')
s=s.replace(' d=numbers(s)',' runtime=v\n if v=="'+q+'":v="'+base+'"\n d=numbers(s)')
s=s.replace(' issues+=health(d,v)',''' detail=None
 if runtime=="'''+q+'''":
  raw,=re.findall('"xe-q6-trace" = <([0-9a-fA-F]+)>',s)
  detail=__import__('decode6').match(bytes.fromhex(raw),choices)
  if choices['rows'] and not detail['rows']:issues.append("unmatched Q6")
 v=runtime
 issues+=health(d,v)''').replace('dict(gt1=gt1','dict(q6=detail,gt1=gt1')
Path('guard.py').write_text(s)
