import csv,statistics as st,collections as co,gzip,io,os,tarfile,json
from pathlib import Path
P=Path(__file__).parent
R=Path(os.environ.get('R',Path('local-archives')))
def load(p):return list(csv.DictReader((P/p).open(encoding='utf-8-sig')))
per=load('days.csv');res=[]
for i,r in enumerate(per):
 if int(r['wd'])>=5:continue
 arc=R/('rep%02d/day_%02d.tar.gz'%(int(r['rep']),i%14+1))
 with tarfile.open(arc,'r|gz',bufsize=1024*512) as tar:
  cls={};ev=[];dest=co.Counter();seen=set()
  for it in tar:
   if it.name.endswith('journey_ledger.csv.gz'):
    f=io.TextIOWrapper(gzip.GzipFile(fileobj=tar.extractfile(it)),encoding='utf-8-sig');next(f)
    for ln in f:
     a,g,t,stage,o,d,dep,arr,length,kind,mode=ln.strip().split(',')
     if float(dep)<46800 and float(arr)>=41400:
      cls[t]=(kind,d,mode)
   if it.name.endswith('junction_events.csv.gz'):
    f=io.TextIOWrapper(gzip.GzipFile(fileobj=tar.extractfile(it)),encoding='utf-8-sig');next(f)
    for ln in f:
     if ',I109,' not in ln:continue
     sec,j,aid,tid=ln.strip().split(',');sec=int(float(sec))
     if not 41400<=sec<46800:continue
     ev.append(sec)
     if 44100<=sec<44400:
      v=cls.get(tid,('unclassified','',''))
      dest[v[1] if v[0]=='lunch_canteen' and v[2]=='walk' and v[1] in ['B031','B032'] else 'other']+=1
      seen.add(tid)
    break
  assert len(ev)==int(r['I109_sum']) and sum(dest.values())==int(r['I109_max'])
  row={k:r[k] for k in ['rep','date','wd','I109_max','I109_sum','I048_max','I028_max']}
  row.update(dict(peak_walk_canteen1=dest['B031'],peak_walk_canteen2=dest['B032'],remaining=dest['other'],distinct_trips=len(seen)))
  for o in [1,2,3,4]:
   c=co.Counter((e-60*o)//300 for e in ev)
   row['offset_%dmin_max'%o]=max(c.values())
  res.append(row)
  with open(P/'diagnosis.csv','w',encoding='utf-8-sig',newline='') as f:
   w=csv.DictWriter(f,fieldnames=res[0].keys());w.writeheader();w.writerows(res)
for col in list(res[0])[3:]:print(col,st.mean(float(r[col]) for r in res))
