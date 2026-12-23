from pathlib import Path
import subprocess,sys
z=Path(sys.argv[1])
p=Path(__file__).resolve().parent
src=(p/'extra.py').read_text()
exec(src[src.index('def compile_file'):src.index('stats=r')])
gl=(z/'tracked.mm').read_text().split('        int rc = 0;')[0]+'return runPart5(dev,80);}}'
for var,kind in [('glRenderer','GL_RENDERER'),('glVersion','GL_VERSION')]:
 gl=gl.replace(next(line for line in gl.splitlines() if 'glGetString('+kind+')' in line),f'char {var}[256]; snprintf({var},256,"%s",(const char*)glGetString({kind}));').replace(f'{var} ? {var} : "null"',var)
changed('gl',gl)
p=(z/'plateau.mm').read_text().replace('if ((idx % 100) == 0 || idx == 10000) {','if (cbs[j].status!=MTLCommandBufferStatusCompleted) failures++; if (idx>0) {')
changed('full',p)
