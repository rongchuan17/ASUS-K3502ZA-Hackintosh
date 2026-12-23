from pathlib import Path
s=Path('frame.py').read_text()
a=s.index('  if not spans');b=s.index('  pick=',a)
s=s[:a]+s[b:]
s=s.replace('pick=[t for _,t,tier,bit,*_ in q if tier==0 and bit==1 and x<=t<y]','pick=[]')
s=s[:s.index(",'tier picks'")]+")\n"
exec(s)
