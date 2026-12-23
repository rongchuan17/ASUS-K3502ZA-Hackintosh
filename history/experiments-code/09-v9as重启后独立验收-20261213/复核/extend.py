from pathlib import Path
import sys,subprocess
z=Path(sys.argv[1])
p=Path(__file__).resolve().parent
src=(p/'extra.py').read_text()
exec(src[src.index('def compile_file'):src.index('a=(m/')])
gl=(z/'tracked.mm').read_text().split('        int rc = 0;') [0]+'return runPart5(dev,80);}}'
gl=gl.replace('const char *glRenderer = (const char *)glGetString(GL_RENDERER);','char glRenderer[256]; snprintf(glRenderer,256,"%s",(const char*)glGetString(GL_RENDERER));').replace('const char *glVersion  = (const char *)glGetString(GL_VERSION);','char glVersion[256]; snprintf(glVersion,256,"%s",(const char*)glGetString(GL_VERSION));')
changed('gl',gl)
xe=(z/'cache.mm').read_text().replace('i <= 1500','i <= 240').replace('(i * 0x9e3779b1u)', '(((i-1)/3+1) * 0x9e3779b1u)').replace('if ((i % 32) == 0 || i == 1500)', 'if (true)').replace('if (w[0] != pat || w[2048] != pat || w[4095] != pat) patErrors++;','if (cb.status != MTLCommandBufferStatusCompleted) patErrors++; for (int j=0;j<4096;j++) if(w[j]!=pat)patErrors++;').replace('unique=1500','unique=80 repeats=3 full_words=983040').replace('return (copyErrors','return hasPat4 && getStats && (copyErrors')
changed('repeat',xe)
changed('longpace',(z/'pace.mm').read_text().replace('runPart2(n,dev,lib,6.0)','runPart2(n,dev,lib,12.0)'))
script=(p/'paired.py').read_text().replace('[0,1,1,0,0,1]','[1,0,0,1,1,0]').replace("'--worker','6'","'--worker','12'").replace("z/'pace'","z/'longpace'").replace("f'pair","f'long").replace("'paired.json'","'long.json'").replace('time.sleep(1)','time.sleep(3)')
(p/'long.py').write_text(script)
