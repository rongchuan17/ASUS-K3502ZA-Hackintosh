from audit import *
data=list(csv.DictReader((e/'frames.csv').open()))
names={'opaque-wide':'不透明全宽','opaque-narrow':'不透明窄窗','sidepilot':'双窗口初测','chat-batch':'聊天前台整组','side-repeat':'原生窗口前台整组','ordinary-side':'其他应用前台整组','credits32':'临时配额 32'}
def fmt(r):
 return '| [{} · {}](证据/{}/{}.json) | {} | {} | {} / {} | {} | {} | {} | {} |'.format(names.get(r['group'],r['group']),r['tag'].replace('native-quiet-r','轻').replace('native-heavy-r','重'),r['group'],r['tag'],r['hv'],r['he'],r['lag50'],r['lag99'],r['pre99'],r['alt'],r['gt33'],r['batches'] or '—')
lines=['| 组别 | 有效率 % | 预期率 % | 呈现 P50 / P99 ms | 排队 P99 ms | 长短交替 | >33 ms | 后台批数 |','|---|---:|---:|---:|---:|---:|---:|---:|']
for group in names:
 for r in data:
  if r['group']==group:lines.append(fmt(r))
check(len(lines)==len(data)+2,'tag')
(e/'table.md').write_text('\n'.join(lines)+'\n')
