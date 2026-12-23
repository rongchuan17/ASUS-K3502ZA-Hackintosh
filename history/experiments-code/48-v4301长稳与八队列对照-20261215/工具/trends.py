"""Self-contained local plots based on the recorded post-release samples."""
from pathlib import Path
import csv,json,statistics as st
dest=Path(__file__).resolve().parents[1]/'分析'
rows=list(csv.DictReader((dest/'retention.csv').open(encoding='utf-8-sig')))
data={}
for v in 'ABCDE':
    r=[t for t in rows if t['v']==v and t['phase']=='idle']
    assert [int(t['seq']) for t in r]==list(range(300))
    data[v]=[[round(int(t[k])/1048576,5) for k in ['gpu','rss','footprint','malloc']]+[sum(int(t[k]) for k in ['heaps','source','textures','shared'])] for t in r]
out="""<!doctype html><html lang="zh-Hans"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>资源释放后的内存变化 · K3502ZA</title>
<style>
body{background:#f4f6f7;margin:0 auto;max-width:970px;padding:26px 18px;color:#172f3e;font:16px/1.65 system-ui,sans-serif}
h1{font-size:clamp(23px,4vw,34px);margin:8px 0}p{margin:5px 0 12px}small{color:#455865}
article{background:white;padding:16px 22px;border-radius:14px;margin-top:18px;border:1px solid #dce4e9}
svg{width:100%;display:block}text{font-size:14px;fill:#455865;font-variant-numeric:tabular-nums}
button{font:inherit;color:inherit;border:1px solid #c9d6de;border-radius:9px;padding:6px 13px;background:white;cursor:pointer;margin:0 4px 6px 0}
button[aria-pressed=true]{color:white;background:#134964;border-color:#134964}
label{display:flex;align-items:center;gap:16px}input{flex:1;accent-color:#134964}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:15px}
th,td{text-align:right;border-bottom:1px solid #e6ecf0;padding:6px 3px}td:first-child,th:first-child{text-align:left}
@media(max-width:580px){article{padding:11px}table{font-size:12px}text{font-size:19px}}
</style>
<small>ASUS K3502ZA　/　2026-12-15　/　30 分钟资源分配对照</small>
<h1>释放资源后，内存回落到哪里？</h1>
<p>每轮分配完成约 2.65 秒后采样，单位为 MiB。每个进程保留 300 个观测点。该阶段未向 GPU 提交渲染或计算命令。</p>
<article>
<div id="tabs"></div><p id="desc"></p>
<svg id="plot" viewBox="0 0 860 320" role="img" aria-label="逐轮空闲时的内存变化"></svg>
<label>第 <b id="idx">300</b> 轮<input type="range" min="1" max="300" value="300" id="range" aria-label="查看轮次"></label>
<table><thead><tr><th>测试进程</th><th>Metal</th><th>RSS</th><th>物理占用</th><th>malloc</th><th>存活数</th></tr></thead><tbody id="values"></tbody></table>
<small>纵轴随选项变化。数值重叠时只显示上层曲线。存活数为跟踪的弱引用中仍有对象的数量。D、E 只分配共享缓冲区，在第 48 轮后停止新分配。</small>
</article>
<p style="margin-top:18px">在第 24、150、300 轮另取系统快照。RSS、系统物理占用、Metal 分配量的统计范围不同，不能相加。详见 <a href="retention_scans.csv">系统扫描数据</a> 和 <a href="../报告.md">报告</a>。</p>
<script>
const data=DATASET;
const names=['A 现用','B 候选默认','C 候选开修正','D 现用缓冲区','E 候选缓冲区'];
const colors=['#007574','#c05208','#5941bb','#007574','#993b86'];
const choices=[['纹理 · Metal',0,'ABC','设备报告的当前分配量。观察每轮空闲后能否回到启动基线。'],['纹理 · RSS',1,'ABC','进程驻留内存。包含分配器保留的空间。'],['纹理 · 物理占用',2,'ABC','系统记录的 phys_footprint，包括部分图形内存。'],['纹理 · malloc',3,'ABC','进程内查询的分配器在用字节。'],['共享缓冲区 · RSS',1,'DE','前 48 轮只用 CPU 写入共享缓冲区，后续轮次不再分配。']];
const el=x=>document.getElementById(x);let mode=1;
function draw(){
 const [,k,arms,desc]=choices[mode],n=+el('range').value;
 const series=[...arms].map(v=>data[v].map(t=>t[k]));
 const low=Math.min(...series.flat()),high=Math.max(...series.flat()),pad=Math.max((high-low)*0.08,0.01);
 const lo=Math.max(low-pad,0),hi=high+pad,x=i=>70+i*769/299,y=v=>274-245*(v-lo)/(hi-lo);
 el('desc').textContent=desc;el('idx').textContent=n;
 [...el('tabs').children].forEach((b,i)=>b.setAttribute('aria-pressed',i===mode));
 let svg='<text x="9" y="17">MiB</text>';
 for(let j=0;j<=5;j++){
  let q=lo+j*(hi-lo)/5;
  svg+='<path d="M70 '+y(q)+' H839" stroke="#dae4eb"/><text x="63" text-anchor="end" y="'+(y(q)+5)+'">'+q.toFixed(hi-lo<1?3:1)+'</text>';
 }
 for(let j of [1,48,100,150,200,250,300])svg+='<text x="'+x(j-1)+'" y="302" text-anchor="middle">'+j+'</text>';
 if(arms==='DE')svg+='<path d="M'+x(47)+' 29 V274" stroke="#687987" stroke-dasharray="4 4"/><text x="'+(x(47)+7)+'" y="168">停止新分配</text>';
 svg+='<path d="M'+x(n-1)+' 29 V274" stroke="#172f3e" stroke-dasharray="5 4"/>';
 let info='';
 for(let i=0;i<arms.length;i++){
  let v=arms[i],a='ABCDE'.indexOf(v),col=colors[a],r=data[v][n-1];
  svg+='<polyline points="'+series[i].map((t,j)=>x(j).toFixed(1)+','+y(t).toFixed(2)).join(' ')+'" fill="none" stroke="'+col+'" stroke-width="2"/><circle cx="'+x(n-1)+'" cy="'+y(r[k])+'" r="4" fill="'+col+'"/>';
  info+='<tr><td style="color:'+col+'">'+names[a]+'</td>'+r.map((f,j)=>'<td>'+(j===4?f:f.toFixed(3))+'</td>').join('')+'</tr>';
 }
 el('plot').innerHTML=svg;el('values').innerHTML=info;
}
choices.forEach(([s],i)=>{const b=document.createElement('button');b.textContent=s;b.onclick=()=>{mode=i;draw()};el('tabs').append(b)});
el('range').oninput=draw;draw();
</script></html>"""
(dest/'内存趋势.html').write_text(out.replace("DATASET",json.dumps(data,separators=(',',':'))))
