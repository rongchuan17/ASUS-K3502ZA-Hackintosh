from build import *
import tempfile,sys
sys.path.insert(0,str(prev/'工具'))
import harness as h
h.versions={'417':current,'426':base,'427':dst}
def run():
 with tempfile.TemporaryDirectory(dir=r) as tmp:
  temp=Path(tmp);case=temp/'nested.m'
  orig=(prev/'工具/lifecycle.m').read_text().split('#ifdef MEASURE')[0]
  case.write_text(orig+(t/'nested.m').read_text())
  for k in h.versions:
   for flag in [False,True]:
    exe=h.compile_case(temp,k,case,checked=flag)
    output=h.run(exe)
    tag=k+('-checked' if flag else '-fast')
    print(tag,output,flush=True);(a/(tag+'.log')).write_text(output)
if __name__=='__main__':run()
