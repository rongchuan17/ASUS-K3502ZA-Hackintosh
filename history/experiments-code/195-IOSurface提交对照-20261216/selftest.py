import tempfile,itertools,contextlib,io
from stats import summarize
def test(rows):
 with tempfile.NamedTemporaryFile('w') as f:
  f.writelines(rows);f.flush()
  with contextlib.redirect_stdout(io.StringIO()) as log:summarize(f.name)
  return log.getvalue()
rows=['-1 0 1 1 1 1 4 1\n']
for r,order in enumerate(list(itertools.permutations(range(3)))*2):
 for m in order:rows.append(f'{r} {m} {1000*m+1} 1 1 1 {1000*m+4} 1\n')
assert '2 minus 0 median us 2.0 positive 12' in test(rows)
for bad in [rows[:-1],rows[:1]+[rows[2]]+rows[2:],rows[:-1]+[rows[-1].replace(' 4 1',' 5 1')]]:
 try:test(bad)
 except AssertionError:continue
 raise ValueError('invalid data accepted')
print('PASS')
