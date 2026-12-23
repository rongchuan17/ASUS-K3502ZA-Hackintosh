from pathlib import Path
def read(p):return next(Path('..').glob(p)).read_text()
s=read('137-*/reuse.mm').replace('512','128').replace('bytesPerRow:2048','bytesPerRow:512').replace('[11]','[64]').replace('ts[12]','ts[65]').replace('i<24','i<16').replace('int mode=modes[i];','int sizes[]={11,32,33,64};int N=sizes[i%4];int mode=N;').replace('j<11','j<N').replace('j<6?','j<(N+1)/2?').replace('j<6)','j<(N+1)/2)').replace('ts[64]=now','ts[N]=now').replace('*11','*64')
Path('probe.mm').write_text(s.replace('j<N','j<64',1))
s=read('138-*/候选/source/queue-candidate.m')
s=s.replace('static bool g_cb_index_active;', '''static bool g_cb_index_active;
static unsigned live,peak,activated,added,removedCount;
__attribute__((destructor)) static void meterReport(void){
 os_unfair_lock_lock(&g_eng_lock);
 fprintf(stderr,"meter %u %u %u %u %u\\n",live,peak,activated,added,removedCount);
 os_unfair_lock_unlock(&g_eng_lock);
}''').replace('g_cb_index_active=true;', 'g_cb_index_active=true;++activated;').replace('g_cb_nodes=n;', 'g_cb_nodes=n;++added;if(++live>peak)peak=live;').replace('    if (!n) return;\n    if (g_cb_index_active)', '    if (!n) return;\n    --live;++removedCount;\n    if (g_cb_index_active)')
Path('meter.m').write_text(s.replace('j<N','j<64',1))
s=read('137-*/run.py').replace('==264','==560').replace("sp.Popen(['./probe'],stdout=f)",'''open(n+'.err','x') as err, sp.Popen(['./probe'],stdout=f,stderr=err,env=dict(os.environ,V9MTL_INITFIX_LOG='1',V9MTL_INITFIX_DISABLE='1',V9MTL_V438_FORCE='1',DYLD_INSERT_LIBRARIES=str(Path('meter.dylib').resolve())) if n.startswith('m') else dict(os.environ,V9MTL_INITFIX_LOG='1'))''')
Path('run.py').write_text(s.replace('j<N','j<64',1))
