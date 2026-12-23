from pathlib import Path
import hashlib,json,re
w=next(Path('..').glob('54-*'))/'工具'
r=json.loads(Path('证据/build2.log').read_text())
cfg=Path('回滚/config.plist').read_bytes().replace(b'NootedGreenK3502ZAV9bf2.kext',b'NootedGreenK3502ZAV9bg.kext')
Path('回滚/v9bg.plist').write_bytes(cfg)
s=(w/'efi.py').read_text().replace('V9bf2CSB3','V9bg').replace('CSB3','v9bg').replace('kernel-v9bf2-csb3','kernel').replace('csb3','v9bg').replace('20261215','20261216')
s=re.sub('682926ee[0-9a-f]{56}',hashlib.sha256(cfg).hexdigest(),s)
s=re.sub('c4d22184[0-9a-f]{56}',r['sha256'],s)
s=s.replace("need((w/'证据/all.log').read_text().endswith('PASS all\\n'),'tests not complete')","need((w/'证据/full.log').read_text().count('PASS 24 cycles')==2 and (w/'证据/index.log').read_text().count('drained')==2,'tests not complete')")
Path('工具/efi.py').write_text(s)
s=(w/'bootcheck.py').read_text().replace('89EA8F2F-BB90-3719-8E3D-07EE96DF40CE',r['module_uuid']).replace('CSB3','v9bg').replace("session=='0536DF00-484A-43CA-A407-11918B4C1502' or ",'').replace("('xe-csb3-',","('xe-bg-','xe-ws1-','xe-gpu-reset-','xe-csb3-',").replace("['xe-csb3-same-to-wait'", "['xe-bg-refresh-bcs','xe-ws1-samples','xe-csb3-same-to-wait'").replace("'-r','-c','IntelAccelerator','-d1','-w0'","'-l','-w0'")
Path('工具/bootcheck.py').write_text(s)
