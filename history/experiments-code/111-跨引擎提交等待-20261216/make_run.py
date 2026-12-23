from pathlib import Path
s=next(Path('..').glob('109-*/retry.py')).read_text()
s=s.replace("args=['8','200']","args=['4','32']").replace('env=dict(os.environ,','env=dict(os.environ,PAIR_EVENT="1",').replace('V9MTL_V430_FORCE','V9MTL_V436_FORCE').replace('v4.30','v4.36')
a=s.index(' v="B"');b=s.index(' ts0=[]',a)
s=s[:a]+''' v="A" if i in [2,3] else "B"
 key="B" if v=="A" else "A"
 lib=str(next(Path("..").glob("112-*/证据/"+key+".dylib")).resolve())
 sp.run(["codesign","--verify","--strict",lib],check=True)
'''+s[b:]
s=s.replace('for _ in range(150):','for _ in range(110):')
s=s[:s.index('for i,v in enumerate(sys.argv')]+'''for i in map(int,sys.argv[1:]):
 run(i,"C")
 log=Path(str(i)+"C-dual.log").read_text()
 assert "checked=256 errors=0 wrong=0" in log and "TIMING invalid=0 compute_start_before_render_end=0" in log
 assert "tmo=0 active=0 pending=0" in log and log.count("EVENT ")==4
 print("builds",re.findall(r"BUILD .*",log),flush=True)
'''
Path('run.py').write_text(s)
