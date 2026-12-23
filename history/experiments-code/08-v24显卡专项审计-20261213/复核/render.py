"""Render this report's limited Markdown subset into an offline reading copy."""
import json,re,html
from pathlib import Path
p=Path(__file__).resolve().parents[1]
src=(p/'审计报告.md').read_text()
data=json.loads((p/'证据/summary.json').read_text())['combined']
def rich(t):
    t=html.escape(t)
    t=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',r'<a href="\2">\1</a>',t)
    t=re.sub(r'\*\*(.*?)\*\*',r'<strong>\1</strong>',t)
    return re.sub(r'`([^`]+)`',r'<code>\1</code>',t)
def bars():
    parts=['<figure><figcaption>前台任务 P99 · 同进程队列对照</figcaption>']
    for q,m in data.items():
        v=m['p50_p95_p99']['total'][2]
        parts.append(f'<div class="bar"><span>{q} 队列</span><span class="track"><i style="width:{v*100/80:.2f}%"></i></span><strong>{v:.2f} ms</strong></div>')
    return ''.join(parts)+'<small>横轴 0 至 80 ms，合并每档两轮。后台工作量随并发度增加。</small></figure>'
out=[]
nav=[]
mode=''
for line in src.splitlines()+['']:
    if mode=='table' and not line.startswith('|'):out.append('</tbody></table></div>');mode=''
    if mode=='ul' and not line.startswith('- '):out.append('</ul>');mode=''
    if not line:continue
    if line.startswith('# '):
        out.append('<h1>'+rich(line[2:])+'</h1>')
    elif line.startswith('## '):
        j=len(nav)+1
        nav.append(f'<a href="#s{j}">{rich(line[3:])}</a>')
        out.append(f'<h2 id="s{j}">{rich(line[3:])}</h2>')
    elif line.startswith('### '):
        out.append(f'<h3 id="item{line[4:6]}">{rich(line[4:])}</h3>')
    elif line.startswith('|'):
        if line.startswith('|---'):continue
        header=mode!='table'
        if header:out.append('<div class="wrap"><table><thead>');mode='table'
        tag='th' if header else 'td'
        cells=[rich(z.strip()) for z in line.strip('|').split('|')]
        if not header and len(nav)==1:
            cells[0]=f'<a href="#item{cells[0]}">{cells[0]}</a>'
            cells[1]=f'<b class="{cells[1]}">{cells[1]}</b>'
        out.append('<tr>'+''.join(f'<{tag}>{v}</{tag}>' for v in cells)+'</tr>')
        if header:out.append('</thead><tbody>')
    elif line.startswith('- '):
        if not mode:out.append('<ul>');mode='ul'
        out.append('<li>'+rich(line[2:])+'</li>')
    else:
        if line.startswith('每段分位数'):out.append(bars())
        cl='intro' if line.startswith('**建议继续') else 'meta' if line.startswith('2026 年') else ''
        out.append(f'<p class="{cl}">{rich(line)}</p>')
css="""
*{box-sizing:border-box}body{margin:0;background:#f5f7fa;color:#182935;font:16px/1.78 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}main{max-width:1180px;margin:auto;display:grid;grid-template-columns:218px minmax(0,1fr);gap:24px;padding:30px 18px}aside{position:sticky;top:28px;align-self:start;font-size:14px}aside a{display:block;padding:6px 0}aside strong{color:#465e70;letter-spacing:.08em}article{background:white;border-top:5px solid #086e72;padding:32px 38px;border-radius:5px;overflow-wrap:anywhere}a{color:#006a77;text-underline-offset:3px}aside a{text-decoration:none}a:hover{text-decoration:underline}h1{font-size:30px;margin:0;line-height:1.35}h2{font-size:24px;border-top:1px solid #dce4e8;padding-top:22px;margin-top:38px}h3{font-size:19px;color:#10475c;margin-top:32px}h2,h3{scroll-margin-top:20px}p,li{margin:12px 0}.intro,figure{padding:18px 22px;background:#ebf6f5;border-left:4px solid #13868a;margin:21px 0}.meta,small{color:#526779;font-size:14px}.wrap{overflow:auto}table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}td,th{padding:10px 9px;text-align:left;vertical-align:top;border-bottom:1px solid #dee7ec}th{background:#203e50;color:white;white-space:nowrap}td:first-child{min-width:42px}tr:nth-child(even){background:#f4f7f9}b{padding:3px 6px;border-radius:4px}.P1{color:#8c3226;background:#fce6de}.P2{background:#fff0cc;color:#7b5200}.P3{background:#e2ebf0;color:#3b5165}code{font-size:14px;background:#eef2f6}figcaption{font-weight:650}.bar{display:grid;grid-template-columns:60px 1fr 82px;align-items:center;gap:10px;margin:9px 0;font-size:14px;font-variant-numeric:tabular-nums}.track{background:#dce8e9}.bar i{background:#08777a;display:block;height:12px}.bar strong{text-align:right}ul{padding-left:22px}@media(max-width:910px){main{display:block;padding:10px}aside{position:static;margin:10px}aside a{display:inline-block;margin-right:16px}article{padding:20px 14px}h1{font-size:24px}}@media print{aside{display:none}main{display:block;padding:0}article{padding:0;border:0}body{font-size:11pt;background:white}tr,figure{break-inside:avoid}h2,h3{break-after:avoid}th{color:#172a36;white-space:normal}.wrap{overflow:visible}table{font-size:9pt}*{print-color-adjust:exact}}
"""
doc='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>K3502ZA · v24 显卡驱动审计</title><style>'+css+'</style><body><main><aside><strong>K3502ZA　/　V24</strong>'+''.join(nav)+'<hr><a href="审计报告.md">Markdown 原文</a><a href="证据/">实测数据</a></aside><article>'+''.join(out)+'</article></main></body></html>'
(p/'审计报告.html').write_text(doc)
