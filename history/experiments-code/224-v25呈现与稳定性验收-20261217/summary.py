import sys,json
for v in json.load(open(sys.argv[1])):
 print(v['tag'],v['fps'],v['interval'],v['longCount'],v['longPct'],v['over25'],v['over33'],'zeros',v['zeroFrames'],'complete before previous',sum(w['completeBeforePrevious']>=0 for w in v['long']))
 print('power',v['power'],'submits',v['submits'],'p99 gpu,acquire,completion,show',*[v[k]['p99'] for k in ['gpu','acquire','commitToComplete','completionToShow']])
