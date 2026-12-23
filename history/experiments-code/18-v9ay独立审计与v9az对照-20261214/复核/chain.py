from pathlib import Path
import json,sys,hashlib
o=Path(__file__).resolve().parents[1];e=o/'证据';base=o.parent/'07-增量诊断'
y=next(base.glob('20261214-v9ay-*'));z=next(base.glob('20261214-v9az-*重载*'))
def get(p):return json.loads(p.read_text())
def sha(p):
 try:return hashlib.sha256(p.read_bytes()).hexdigest()
 except OSError as err:return type(err).__name__
prev=None
for d in [y,z]:
 g=get(next(d.glob('deploy/apply-live*.json')))
 b=d/'deploy/backups'
 l=get(b/'last-known-good.json');s=Path(l['snapshot']);m=get(s/'snapshot.json')
 print(d.name,get(b/'tx-journal.json')['state'],l['known_good_reason'],s.name,'complete',m['complete'],'pointer',str(s)==g['snapshot_before'])
 print('kext',g['active_kext_sha256'],'boot-args change',g['boot_args_changed'],'same config',g['before_config_sha256']==g['after_config_sha256'])
 if prev:print('previous kext/config match',prev['active_kext_sha256']==m['active_kext_sha256'],prev['after_config_sha256']==g['before_config_sha256'])
 prev=g
 for name,h in {'EFI/OC/config.plist':m['config_plist_sha256'],'EFI/OC/Kexts/'+m['active_kext']+'/Contents/MacOS/NootedGreen':m['active_kext_sha256'],**{'files/'+k:v['sha256'] for k,v in m['files'].items()}}.items():
  actual=sha(s/name)
  print(Path(name).name,h[:12],'MATCH' if actual==h else actual)
now=get(e/'end.json')
print('current changes vs v9ay',[Path(k).name for k,v in m['files'].items() if now['install_details'][Path(k).name]['actual']!=v['sha256']])
for d in [y,z]:
 covered=set(ln.split(maxsplit=1)[1].lstrip('*') for ln in (d/'SHA256SUMS.txt').read_text().splitlines())
 for p in [*d.glob('deploy/apply-live*.json'),*d.glob('evidence/post*/*.json'),*d.glob('deploy/backups/*.json'),*d.glob('deploy/backups/snapshots/*/snapshot.json')]:
  print(str(p.relative_to(d)) in covered,sha(p),p.relative_to(d))
