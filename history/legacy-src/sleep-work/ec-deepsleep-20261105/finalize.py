from pathlib import Path
import json,struct,hashlib,collections,plistlib,subprocess
R=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def sections(p):
 d=p.read_bytes();off=32;out={}
 for _ in range(struct.unpack_from('<I',d,16)[0]):
  cmd,size=struct.unpack_from('<II',d,off)
  if cmd==0x19:
   for j in range(struct.unpack_from('<I',d,off+64)[0]):
    at=off+72+j*80;sn=d[at:at+16].split(b'\0')[0].decode();sg=d[at+16:at+32].split(b'\0')[0].decode();a,n,f=struct.unpack_from('<QQI',d,at+32)
    if f and sg!='__DWARF':out[sg+','+sn]=d[f:f+n]
  off+=size
 return out
base=R/'baseline-build/NootedGreen.kext/Contents/MacOS/NootedGreen'
cand=R/'candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen'
a=sections(R/'efi-before/NootedGreen');b=sections(base)
comparison={k:a[k]==b.get(k) for k in a}
assert all(v for k,v in comparison.items() if k!='__TEXT,__const'),comparison
assert a['__TEXT,__const'].replace(b'2026-10-31',b'2026-11-02')==b['__TEXT,__const']
def warnings(mode):
 c=collections.Counter()
 for row in json.loads((R/(mode+'-build/log.json')).read_text()):
  for line in row['stderr'].splitlines():
   if ': warning:' in line:c[line.split(': warning:',1)[1].strip()]+=1
 return c
bw,cw=warnings('baseline'),warnings('candidate');assert not cw-bw
config=plistlib.loads((R/'efi-before/config.plist').read_bytes())
n=config['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82'];args=n['boot-args'].split();assert '-ngreenecdeepsleep' not in args;args.append('-ngreenecdeepsleep');n['boot-args']=' '.join(args)
(R/'config.candidate.plist').write_bytes(plistlib.dumps(config,sort_keys=False))
old=plistlib.loads((R/'efi-before/config.plist').read_bytes());config['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82']['boot-args']=old['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82']['boot-args'];assert config==old
subprocess.run(['codesign','--verify','--strict',str(cand.parents[2])],check=True)
proof={'baseline_vs_EFI_sections':comparison,'baseline_const_only_build_date_changed':True,'source_changed':['kern_green.cpp'],'worker_changes_included':False,'warnings_baseline':sum(bw.values()),'warnings_candidate':sum(cw.values()),'new_warnings':dict(cw-bw),'candidate_sha256':sha(cand),'backup_binary_sha256':sha(R/'efi-before/NootedGreen'),'backup_config_sha256':sha(R/'efi-before/config.plist'),'staged_config_only_adds_boot_arg':True,'installed':False,'ordinary_boot_qualified':False,'sleep_fixed':False,'power_actions':[]}
(R/'verification.json').write_text(json.dumps(proof,indent=2)+'\n');print(json.dumps(proof))
