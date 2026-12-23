from pathlib import Path
src=next(Path('..').glob('44-*'))/'候选/metal-v430/source'
base=Path('日用候选/source')
for p in src.glob('*.m'):
    s=p.read_text()
    if p.name=='queue-candidate.m':
        assert s.count('"v4.30"')==1 and s.count('V9MTL_V430_FORCE')==1
        s=s.replace('"v4.30"','"v4.30.1"').replace('V9MTL_V430_FORCE','V9MTL_V4301_FORCE')
    if p.name=='v9depthfix.m':
        v=Path('候选/source/v9depthfix.m').read_text()
        snip=v[v.index('// An allocation descriptor'):v.index('static id new_tex(')]
        s=s.replace('static id new_tex(',snip+'static id new_tex(')
        s=s.replace('    MTLTextureDescriptor *td=desc;', '''    MTLTextureDescriptor *td=desc;
    id color=v9_color_target(self,td);
    if(color)return color;''')
    (base/p.name).write_text(s)
