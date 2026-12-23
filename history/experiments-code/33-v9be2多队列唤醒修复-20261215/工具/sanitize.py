from compile import *
for n in ['group','matrix','fixture']:
 path=base/'工具/fixture.m' if n=='fixture' else r/('工具/'+n+'.m')
 text=fixture('424',path,['-DEARLY','-fsanitize=address,undefined','-fno-sanitize-recover=all'],n=='matrix')
 (a/(n+'-sanitized.txt')).write_text(text)
 print(n,text.splitlines()[-1],flush=True)
