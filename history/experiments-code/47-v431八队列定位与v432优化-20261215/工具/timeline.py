from pathlib import Path
s=Path('工具/stamp.mm').read_text().replace('start,end,cpu;', 'start,end,cpu,gs,ge;')
s=s.replace('[a waitUntilCompleted];','''[a waitUntilCompleted];
    result.details[k*2].gs=(U)(a.GPUStartTime*1e9);
    result.details[k*2].ge=(U)(a.GPUEndTime*1e9);''')
s=s.replace('stamp(a.x[8]));puts("");','stamp(a.x[8]));printf(" %llu %llu",a.gs,a.ge);puts("");')
Path('工具/timeline.mm').write_text(s)
p=Path('工具/run.py')
s=p.read_text().replace("if exe=='stamp'","if exe in ('stamp','timeline')").replace("elif group=='stamp':","elif group=='timeline':pairs('timeline',['431','432'],5,['8','240'])\nelif group=='stamp':")
p.write_text(s)
