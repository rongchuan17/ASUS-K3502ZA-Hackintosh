from pathlib import Path
import re,subprocess,sys
f=Path(__file__).resolve().parent
z=Path(sys.argv[1]);z.mkdir(exist_ok=True)
source,=(f.parents[1]/'07-增量诊断').glob('20261209-2250*/test_depth_matrix.m')
s=source.read_text()
s=re.sub(r'else if\(!strcmp\(argv\[i\],"--fix"\)\).*?else if\(!strcmp\(argv\[i\],"--post-stencil-clear"\)', 'else if(!strcmp(argv[i],"--post-stencil-clear")',s)
s='\n'.join(line for line in s.splitlines() if 'Ivar iv=' not in line and '(*ensure)' not in line)
s=s.replace('void*h=NULL;', 'void*h=NULL;BOOL coverage=YES;')
s=s.replace('if(!z){','h=dlopen("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib",RTLD_LAZY|RTLD_NOLOAD); if(!h)return 5; if(!z){')
s=re.sub(r' infoPitch=.*?\+0xcc\)\);',r' pixels=%u\\n",nz,good,lo,hi,N*N);coverage=(good==N*N);',s)
s=s.replace('stats(&l,&s,&installed,&guard);','if(!stats)return 6;stats(&l,&s,&installed,&guard);').replace('if(!installed||guard)return 4;','').replace('return fix?(ok?0:1):0;', 'return ok&&coverage?0:1;')
assert 'm_Info' not in s and '--fix' not in s and 'coverage=(good' in s
(f/'depth.m').write_text(s+'\n')
subprocess.run(['clang','-O2','-fobjc-arc','-framework','Foundation','-framework','Metal',str(f/'depth.m'),'-o',str(z/'depth')],check=True)
