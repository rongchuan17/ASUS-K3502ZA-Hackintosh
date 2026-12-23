from pathlib import Path
s=Path('meter.mm').read_text().replace('auto start=now();','int pack=1<<mode;auto start=now();')
s=s.replace('cb[j]=[(j<(N+1)/2?q2:q) commandBuffer];','if(j%pack==0)cb[j]=[(j<(N+1)/2?q2:q) commandBuffer];else cb[j]=cb[j-j%pack];')
s=s.replace('   scheduled[j]=0;','   if(j%pack)continue;\n   scheduled[j]=0;')
i=s.index('  auto lane=')
j=s.index('  stats(nullptr',i)
s=s[:i]+'''  auto launch=now();
  for(int k=0;k<split;k+=pack){submit(k);submit(k+split);}
'''+s[j:]
s=s.replace('j<N;j++){[cb[j] waitUntilCompleted]', 'j<N;j+=pack){[cb[j] waitUntilCompleted]').replace('j<N;j++){\n   printf','j<N;j+=pack){\n   printf')
Path('pack.mm').write_text(s)
Path('packed.py').write_text(Path('cool.py').read_text().replace("'./meter'","'./pack'").replace('==416','==212'))
