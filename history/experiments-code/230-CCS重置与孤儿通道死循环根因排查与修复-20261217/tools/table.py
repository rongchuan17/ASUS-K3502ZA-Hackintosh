import json
from pathlib import Path
data=json.loads(Path('evidence/reports.json').read_text())
def table(header,rows):
 print('| '+' | '.join(header)+' |')
 print('|'+'---|'*len(header))
 for row in rows: print('| '+' | '.join(map(str,row))+' |')
def fmt(r):
 s=r['time'];return s[:5]+' '+':'.join(s[i:i+2] for i in [6,8,10])
table(['上海时间','Application','签名','标挂环','RCS','CCS','BCS','RCS 尾−头 B'],[[fmt(r),r['app'],r['sig'],r['hung'],r['R'],r['C'],r['B'],r['delta']] for r in data])
print('\n以下数据取原始寄存器表，十六进制省略 0x。EL 为低位寄存器 0x2234 或 0x22234。F/F 表示报告两个 Active 字段均为 FALSE，未解码处以空缺表示。\n')
table(['日期时间','R IPEHR','R INSTDONE','R ACTHD','R EL','Active','R EMR','B IPEHR','B EL'],[[fmt(r),*[r[k][2:] for k in ['RIPEHR','RINSTDONE','RACTHD','REL']],'F/F' if r['active']=='FALSE / FALSE' else '—',*[r[k][2:] for k in ['REMR','BIPEHR','BEL']]] for r in data])
