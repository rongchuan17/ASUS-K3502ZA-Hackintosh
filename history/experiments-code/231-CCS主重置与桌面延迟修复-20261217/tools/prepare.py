from pathlib import Path
import hashlib,re,subprocess
old=next(Path('..').glob("230-*/deploy"))
d=Path('deploy')
cfg=(old/'config.ccs1.plist').read_bytes()
sha=lambda data:hashlib.sha256(data).hexdigest()
assert sha(cfg)=='cd24a0db5b098a0582696c90025a06916bf5018cab574bc4c255e0f49307104c'
new=cfg.replace(b'NootedGreenK3502ZAV26CCS1.kext',b'NootedGreenK3502ZAV26CCS2.kext')
assert len(new)==len(cfg) and sum(a!=b for a,b in zip(cfg,new))==1
oc=Path('../04-原始工程快照/02-ChatGPT服务器工程/work/asus-sleep-audit-20261030/capture-channel-audit/reference/oc-1.0.7/Utilities/ocvalidate/ocvalidate')
out=[]
for name,blob in [('config.before-ccs2-20261217.plist',cfg),('config.ccs2.plist',new)]:
 p=d/name;p.write_bytes(blob)
 print(name,sha(blob))
 subprocess.run(['/usr/bin/plutil','-lint',p],check=True)
 r=subprocess.run([oc,p],capture_output=True,text=True)
 s=r.stdout+r.stderr;p.with_suffix('.oclog').write_text(s)
 out.append((r.returncode,re.sub(r'validating .*? in \d+ ms\.', 'validating CFG in X ms.',s)))
assert out[0]==out[1] and out[0][0]==1 and out[0][1].count('No schema for HideVerbose')==4
print('ocvalidate identical, four existing HideVerbose errors')
s=(old/'deploy_ccs1.py').read_text().replace('ccs1','ccs2').replace('CCS1','CCS2')
s=s.replace('restore its v26','restore its CCS1')
s=s.replace("CCS = 'NootedGreen", "PREV = 'NootedGreenK3502ZAV26CCS1.kext'\nCCS = 'NootedGreen")
s=s.replace("OLD = '29a8","BASE = '29a8").replace("NEW = 'cd24","NEW = '"+sha(new)+"'\nOLD = 'cd24")
s=s.replace("CCS:'ef23", "CCS:'883d9291bf45283f535b30db9c98e05df86c3c68a25349c0abaa4201b67838ad',\n        PREV:'ef23")
s=s.replace('V26.encode()', 'PREV.encode()').replace("add['BundlePath']==V26","add['BundlePath']==PREV")
s=s.replace("    if ready or (oc/BACK).exists():","""    require(sha((oc/'config.before-ccs1-20261217.plist').read_bytes())==BASE,'base v26 backup mismatch')
    bundle(oc/'Kexts'/PREV,PREV)
    if ready or (oc/BACK).exists():""").replace("==old,'v26 backup mismatch'","==old,'CCS1 backup mismatch'")
s=s.replace("        bundle(oc/'Kexts'/V26,V26)\n        switch","        bundle(oc/'Kexts'/PREV,PREV)\n        switch")
s=s.replace("            put(oc/'config.plist',old)","""            p=next(HERE.parent.parent.glob('230-*/candidate-build'))/PREV
            shutil.copytree(p,oc/'Kexts'/PREV,copy_function=shutil.copyfile)
            put(oc/'config.before-ccs1-20261217.plist',next(HERE.parent.parent.glob('230-*/deploy/config.before-ccs1-20261217.plist')).read_bytes())
            put(oc/'config.plist',old)""")
s=s.replace("            bundle(oc/'Kexts'/V26,V26)","            bundle(oc/'Kexts'/PREV,PREV)")
s=s.replace('CCS if install else V26','CCS if install else PREV').replace("'v26 OK'","'v26 and CCS1 OK'")
(d/'deploy_ccs2.py').write_text(s)
