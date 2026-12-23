from pathlib import Path
s=Path('run.py').read_text().replace('from q3guard','from extended').replace('recheck.json','recheck2.json').replace('if k.startswith(("csb-","bcs5-"))','if k.startswith(("csb-","bcs5-")) or "wait-timeout" in k').replace('"csb-sem-fix-invalid","csb-sem-fix-abort"','"csb-sem-fix-abort"')
s=s.replace(" print('start',temps[-3:],flush=True)",""" check(n+'-ready')
 if temp()>70:raise RuntimeError('warm after check')
 print('start',temps[-3:],flush=True)""")
Path('retry.py').write_text(s)
