from final import *
from test import methods
from collections import Counter
import csv,datetime,re,tempfile,statistics as st
def warnings(p):
 rows=json.loads((p/'candidate-build/log.json').read_text());check(all(x['returncode']==0 for x in rows),'build log')
 return Counter(m for row in rows for m in re.findall(r'warning: (.*)',row['stderr']))
def csvrows(p):return list(csv.DictReader(p.read_text().splitlines()))
def verify():
 verifyref();details={}
 for i in range(31,39):
  p=next(ws.glob(str(i)+'-v9be2*'))
  items=(p/'SHA256SUMS.txt').read_text().splitlines()
  for x in items:
   h,file=x.split('  ',1);check(sha(p/file)==h,file)
  details[str(i)]=len(items)
 base=tree(ref/'source')
 for name,p,e in [('Retry39',lab,a),('Rotate39',rot,out),('Wait39',limited,a2),('Wait39b',final,a2)]:
  files=tree(p/'source')
  check(files.keys()==base.keys() and sorted(f for f in files if files[f]!=base[f])==['ASUSRcsPriSched.hpp','kern_gen11.cpp'],'scope')
  for stage in ('before','compiled','after'):check(files==json.loads((p/('candidate-build/source-manifest-'+stage+'.json')).read_text()),stage)
  with tempfile.TemporaryDirectory(dir=r) as tmp:
   dest=Path(tmp)/'source';shutil.copytree(ref/'source',dest)
   sp.run(['/usr/bin/patch','-s','-p1','-i',p/'changes.diff'],cwd=dest,check=True)
   check(tree(dest)==files,'delta')
  if p in (rot,limited):
   delta=warnings(p)-warnings(ref)
   check(not warnings(ref)-warnings(p) and len(delta)==1 and list(delta.values())==[2] and 'implicit conversion changes signedness' in next(iter(delta)),'exploratory warnings')
   check(sum(x['stderr'].count('ASUSRcsPriSched.hpp:195:55: warning: implicit conversion changes signedness') for x in json.loads((p/'candidate-build/log.json').read_text()))==2,'warning location')
  else:check(warnings(ref)==warnings(p),'warnings')
  info=json.loads((p/'candidate-build/result.json').read_text())
  check(not info['installed'] and not info['power_actions'],'offline')
  binary=Path(info['kext'])/'Contents/MacOS/NootedGreen'
  check(info['sha256']==sha(binary) and info['module_uuid'] in sp.check_output(['/usr/bin/dwarfdump','--uuid',binary],text=True),'id')
  sp.run(['/usr/bin/codesign','--verify','--strict',info['kext']],check=True)
  check(methods(p)[0]==(e/'after-wait.inc').read_text() and methods(ref)[0]==(e/'before-wait.inc').read_text(),'wait')
  check(methods(p)[1]==methods(mask)[1],'mask35')
  if p==final:
   h=(p/'source'/hname).read_text()
   check(sub(h,'static_cast<uint32_t>(__builtin_ctzll(rem))','__builtin_ctzll(rem)')==(limited/'source'/hname).read_text(),'typed adjustment')
   check(sub((p/'source/kern_gen11.cpp').read_text(),'v9be2-wait39b','v9be2-wait39')==(limited/'source/kern_gen11.cpp').read_text(),'label')
   def code_bytes(k):
    path=k/'candidate-build/objects/kern_gen11.o'
    lines=sp.check_output(['/usr/bin/otool','-s','__TEXT','__text',path],text=True).splitlines()[2:]
    buf=bytearray()
    for line in lines:
     pos,rest=line.split(maxsplit=1);check(int(pos,16)==len(buf),'section offsets')
     buf.extend(bytes.fromhex(rest))
    check(len(buf)>10000,'text')
    return bytes(buf)
   x,y=code_bytes(limited),code_bytes(final)
   def relocs(k):
    obj=k/'candidate-build/objects/kern_gen11.o'
    lines=sp.check_output(['/usr/bin/otool','-rv',obj],text=True).split('Relocation information (')[1].splitlines()
    check(lines[0].startswith('__TEXT,__text)'),'relocs')
    strings=sp.check_output(['/usr/bin/otool','-s','__TEXT','__cstring',obj],text=True).splitlines()[2:]
    blob=bytes.fromhex(' '.join(line.split(maxsplit=1)[1] for line in strings))
    syms=sp.check_output(['/usr/bin/nm','-n',obj],text=True).splitlines()
    return lines,blob,[(int(z[:16],16),z[19:]) for z in syms if re.match(r'^[0-9a-f]{16} [Tt] ',z)]
   rel,strings,symbols=relocs(limited);rel2,strings2,symbols2=relocs(final)
   check(rel==rel2 and symbols==symbols2 and len(x)==len(y),'layout')
   check(strings.replace(b'v9be2-wait39\x00',b'v9be2-wait39b\x00')==strings2,'string table')
   copy=bytearray(y);adjusted=0
   for z in rel[2:]:
    if not z.endswith('(__TEXT,__cstring)'):continue
    pos=int(z.split()[0],16)
    if x[pos:pos+4]==y[pos:pos+4]:continue
    check(z.split()[1:5]==['True','long','False','SIGNED'],'reloc type')
    check(int.from_bytes(y[pos:pos+4],'little')==int.from_bytes(x[pos:pos+4],'little')+1,'delta')
    copy[pos:pos+4]=x[pos:pos+4];adjusted+=1
   check(x==copy,'instructions after string relocation')
   tested={}
   for idx,(pos,sym) in enumerate(symbols):
    if not any(f in sym for f in ['xeRcsEvalWorkQueues','xeEvalWait','xeEvalWorkQueues']):continue
    end=symbols[idx+1][0];check(x[pos:end]==y[pos:end] and end>pos,'scheduler bytes')
    tested[hex(pos)]=end-pos
   check(len(tested)==5,'five functions')
   details['gen11_text']=dict(length=len(x),changed_string_offsets=adjusted,same_scheduler_bytes=tested)
  elif p==limited:
   check(sha(limited/'source/ASUSRcsPriSched.hpp')==sha(rot/'source/ASUSRcsPriSched.hpp'),'same RCS')
   check(sha(e/'fast.log')==sha(e/'checked.log') and 'two_to_dense=3' in (e/'fast.log').read_text(),'bounded')
  else:
   for test in ('base','wait','ring','rcs'):check(sha(e/(test+'-fast.log'))==sha(e/(test+'-checked.log')),test)
   check(methods(p)[1]==(e/'lab.inc').read_text(),'compiled base')
  details[name]=dict(files=len(files),warning_count=sum(warnings(p).values()),uuid=info['module_uuid'],sha=sha(binary))
 check(sha(a/'membership-checked.log')==sha(a/'membership-fast.log'),'tiers')
 for p in (a,out):
  for n in ('wait','base','ring','rcs'):check(sha(p/(n+'-fast.log'))==sha(a/(n+'-fast.log')),'parity')
 for dest,tag,blocks,name in [(a,'',8,'retry'),(out,'',8,'rotate'),(a,'repeat-',16,'repeat')]:
  raw=csvrows(dest/'timings.csv') if not tag else csvrows(a/'repeat.csv')
  summary=csvrows(dest/(tag+'summary.csv'))
  check(len(raw)==blocks*28*4 and len(summary)==28,'timing')
  for z in summary:
   vals=[x for x in raw if all(x[k]==z[k] for k in ['sparse','bound','one_ready'])]
   dif=[]
   for j in range(blocks):
    run=[x for x in vals if int(x['block'])==j]
    check(''.join(x['order'] for x in run) in ('ABBA','BAAB'),'order')
    b,c=[st.mean(float(x['ns_per_call']) for x in run if x['order']==letter) for letter in ('A','B')]
    dif.append(100*(c/b-1))
   check(round(st.median(dif),2)==float(z['paired_pct']) and sum(x<0 for x in dif)==int(z['faster']),'paired stats')
  details[name+'_timings']={'faster':sum(float(x['paired_pct'])<0 for x in summary),'above_10':sum(float(x['paired_pct'])>10 for x in summary),'at_least_75pct':sum(int(x['faster'])>=.75*blocks for x in summary)}
 for dest in [a,a2]:
  trials=csvrows(dest/'cost.csv');check(len(trials)==864,'cost')
  summary=csvrows(dest/'cost-summary.csv')
  for x in summary:
   rows=[z for z in trials if z['bound']==x['bound'] and z['mode']==x['mode']]
   check(len(rows)==48,'trials')
   for v,tag in enumerate(['old','new']):
    g=[z for z in rows if int(z['variant'])==v]
    check(all(z['calls']==x[tag+'_calls'] and z['filled']==x[tag+'_selected'] for z in g),'coverage')
    ns=[st.mean(float(z['ns']) for z in g if int(z['block'])==i) for i in range(12)]
    check(round(st.median(ns),2)==float(x[tag+'_ns']),'time')
 rows=csvrows(a/'ccs-starts.csv')
 check(len(set((x['session'],x['seq']) for x in rows))==len(rows)==1679,'unique')
 details['controls']={}
 for us in (40,50,100,200,500):
  g=[x for x in rows if x['kind']=='open' and x['prior_render']=='0x1' and x['next_event']!='cut' and float(x['prior_us'])<=us and int(x['render_end'])]
  details['controls'][us]=dict(n=len(g),boots=len(set(z['session'] for z in g)),types=Counter(z['next_event'] for z in g),max_us=max(float(x['duration_us']) for x in g))
 check(details['controls'][100]['n']==73,'100us')
 check(sha(Path('/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib'))==json.loads((next(ws.glob('38-v9be2*'))/'证据/verified.json').read_text())['userlib'],'library')
 details['last_report']=max(x.name[7:24] for x in Path('/Library/Logs/DiagnosticReports').glob('Kernel_*.gpuRestart'))
 details['checked']=datetime.datetime.now().astimezone().isoformat()
 (a/'verified.json').write_text(json.dumps(details,indent=2))
 print(details)
if __name__=='__main__':verify()
