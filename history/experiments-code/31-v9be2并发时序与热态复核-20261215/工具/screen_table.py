from context import *
from verify423 import data
def build():
 d=out/'reference'
 r=data(d/'audit.csv')
 t=data(d/'summary.csv')
 check(len(r)==8 and len(t)==4,'table')
 doc=['## P1　原版呈现探针验收','',
 '本轮在同一启动交替测试两个库。A 为现用 v4.17，C 为候选 v4.23。保留原版 v7 的 mode 12、三缓冲、最多一帧在途和原有相位逻辑，使用 120 Hz 下每秒 60 帧的显示请求。每轮 30 秒，预期 1,799 个间隔，以 16.667 ± 2.2 ms 为命中。有效命中与预期命中均需达到 95%，端到端 P50 ≤ 32 ms、P99 ≤ 45 ms，且不允许非正间隔、命令错误或后台计算错误。候选仅切换测试进程的库，测量对象是测试表面的显示回执。','',
 '| 轮次 | 预期 / 有效命中 | 端到端 P50 / P99 ms | 提交至 GPU 开始 P99 ms | 非正间隔 | 后台批次/s | 封装 W | 峰值 ℃ | 通过 |',
 '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
 for x in r:
  work=x['work_s'] if x['load']=='heavy' else '轻载'
  verdict='是' if x['passed']=='True' else '否'
  doc.append(f"| {x['tag']} | {x['he']}% / {x['hv']}% | {x['p50']} / {x['p99']} | {x['queue99']} | {x['nonpos']} | {work} | {x['pkg']} | {x['peak']} | {verdict} |")
 doc+=['','[两版逐轮回执](证据/reference/results.csv) · [逐帧独立审查](证据/reference/audit.csv) · [每组汇总](证据/reference/summary.csv) · [重复时间戳](证据/reference/repeats.csv) · [验收算法](工具/accept.py)','']
 for x in t:
  if x['load']!='heavy':continue
  doc.append(f"- {x['version']} 重载通过 {x['passed']}/{x['rounds']}，三轮预期命中率均值 {float(x['he']):.2f}%，端到端 P99 均值 {float(x['p99']):.2f} ms，排队 P99 均值 {float(x['queue99']):.2f} ms。{x['bad']} 个异常间隔中，{x['early_both']} 个请求间隔合格且两帧均提前至少 8.33 ms 报告 GPU 完成。")
 doc+=['','上述汇总取各轮算术均值，分位数也按轮次取均值。非正显示间隔或后台未覆盖探针进程全程均令相应轮次无效且判失败，仍纳入描述性统计。未用补测替换失败记录。后台批次/s 为探针进程运行时间内完成的批次数除以实际时长。']
 if not (d/'repeats.csv').is_file():doc=[l.replace(' · [重复时间戳](证据/reference/repeats.csv)','') for l in doc]
 (out/'screen-section.md').write_text('\n'.join(doc)+'\n')
if __name__=='__main__':build()
