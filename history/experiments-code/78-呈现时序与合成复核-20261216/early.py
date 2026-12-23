from pathlib import Path
s=Path('waves.mm').read_text().replace('usleep(400000);','')
s=s[:s.index('    if(k==200)')]+s[s.index('    unsigned idx=k;'):]
a=s.index('    if(k==0)trace[j][1]=')
b=s.index('    if(k==0)trace[j][8]=')
render=s[a:b]
import re
r=re.sub('if\\(k==0\\)trace\\[j\\]\\[.\\]=ticks\\(\\);','',render)
r=r.replace('auto &x=result.timeline[k];','auto &x=initial;').replace('id<MTLCommandBuffer> a=','a=').replace('result.commits.push_back((x.b-x.a)*1e-6);','')
s=s[:a]+'''    auto &x=result.timeline[k];id<MTLCommandBuffer> a=nil;
    if(k==0 && early){
      a=first;x=initial;
    }else{
'''+r.replace('auto &x=initial;','')+'''
    }
    result.commits.push_back((x.b-x.a)*1e-6);
'''+s[b:]
s=s.replace('  dispatch_group_async(group,','''  Sample initial={};id<MTLCommandBuffer> first=nil;
  if(early){
    unsigned idx=0;id<MTLCommandBuffer> a=nil;
'''+r+'''
    first=a;
  }
  dispatch_group_async(group,''')
s=s.replace(' fprintf(stderr,"STAGE 152',' bool early=getenv("EARLY_RENDER")!=NULL;fprintf(stderr,"EARLY %d\\n",early);\n fprintf(stderr,"STAGE 152')
Path('early.mm').write_text(s)
s=Path('observed.py').read_text().replace("exe='./waves'","exe='./early'").replace("['8','400']","['8','200']").replace(" env['V9MTL_V430_FORCE'",''' env.pop("EARLY_RENDER",None)
 if int(name[:-6])%4 in (1,2):env["EARLY_RENDER"]="1"
 env['V9MTL_V430_FORCE' ''')
Path('early_run.py').write_text(s)
