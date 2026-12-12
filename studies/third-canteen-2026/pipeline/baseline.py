import hashlib, tarfile, gzip, io, json, csv, statistics as st, os, sys, collections as co, datetime,math
from pathlib import Path
P=Path(__file__).parent
S=Path(os.environ.get('S',Path(__file__).resolve().parents[3]))
R=Path(os.environ.get('R',Path('local-archives')))
F=S/'results/18700-14d'
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):return json.loads(p.read_text())
def save(f,rows):
 with open(P/f,'w',encoding='utf-8-sig',newline='') as o:
  w=csv.DictWriter(o,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
def avg(a):return round(st.mean(a),3) if a else None
def hm(m):return f'{m//60:02d}:{m%60:02d}'
points={x['id']:x for x in csv.DictReader((S/'output/collection_points_detailed.csv').open(encoding='utf-8-sig'))}
print('points',len(points),co.Counter(x['category'] for x in points.values()),flush=True)
net=sha(S/'scut_campus_ped.net.xml')
data=[];curves=[];raw=[];ends=range(690,780,5)
ids=['I109','I048','I028','I075','B031','B032']
for row in csv.DictReader((F/'daily_summary.csv').open(encoding='utf-8-sig')):
 rep='rep%02d'%int(row['replicate']); d=int(row['day']);dd=F/rep/('day%02d'%d)
 report=load(dd/'run_report.json'); meta=load(dd/'backup_manifest.json'); archive=R/rep/meta['archive']
 assert report['agents']==18700 and report['all_walks_arrived'] and report['all_rides_arrived'] and report['network_sha256']==meta['network_sha256']==net and report['sumo_person_trips']==int(row['trips'])
 assert meta['archive_sha256']==sha(archive)
 tab={k:[] for k in ids};distinct=set();n=0
 with gzip.open(dd/'training_points_5min.csv.gz','rt',encoding='utf-8-sig') as f:
  next(f)
  for line in f:
   dt,wd,m,k,lat,lon,a,l,p,occ,pop,syn=line.rstrip().split(',')
   assert dt==row['date'] and pop=='18700' and syn=='1'
   n+=1;distinct.add(k)
   if k in tab and int(m) in ends:tab[k].append((int(m),int(p if k.startswith('I') else a)))
 assert n==len(points)*288 and distinct==set(points)
 base={'rep':int(row['replicate']),'date':row['date'],'wd':datetime.date.fromisoformat(dt).weekday(),'seed':row['seed']}
 rec={**base,'trips':row['trips'],'npoints':len(points),'package_sha256':meta['archive_sha256'],'peak_child_MB':report['peak_memory_mb'],'SUMO':report['sumo_version']}
 for k,v in tab.items():
  v.sort();assert len(v)==18
  rec[k+'_max']=max(t for m,t in v);rec[k+'_peak_start']=hm(max(v,key=lambda x:x[1])[0]);rec[k+'_sum']=sum(t for m,t in v)
 for i,m in enumerate(ends):curves.append({**base,'bin_start':hm(m),**{k:v[i][1] for k,v in tab.items()}})
 data.append(rec)
save('days.csv',data);save('counts.csv',curves)
for wd in [True,False]:
 print('weekday',wd)
 for k in ids:
  a=[r[k+'_max'] for r in data if (r['wd']<5)==wd];print(k,min(a),avg(a),max(a),avg([r[k+'_sum'] for r in data if (r['wd']<5)==wd]))
 for m in ends:
  cur=[r for r in curves if (r['wd']<5)==wd and r['bin_start']==hm(m)]
  print(hm(m),*[avg([r[k] for r in cur]) for k in ids])
print('archives ok',flush=True)
for rec in data:
 rep='rep%02d'%rec['rep']; d=(datetime.date.fromisoformat(rec['date'])-datetime.date(2026,11,16)).days+1
 archive=R/rep/('day_%02d.tar.gz'%d)
 with tarfile.open(archive,mode='r|gz',bufsize=1024*512) as tar:
  walks={};events=co.Counter();atj=set();both=set();allj=set();nb=0;cohort=co.Counter();north=set()
  for it in tar:
   nm=it.name
   if nm.endswith('journey_ledger.csv.gz'):
    f=io.TextIOWrapper(gzip.GzipFile(fileobj=tar.extractfile(it)),encoding='utf-8-sig')
    next(f)
    for ln in f:
     aid,g,tid,stage,ori,dest,dep,arr,length,kind,mode=ln.strip().split(',')
     if kind=='lunch_canteen' and mode=='walk' and dest in ['B031','B032'] and 41400<=float(dep)<46800:
      assert tid not in walks
      walks[tid]=(float(arr)-float(dep),float(length),ori,dest,float(dep))
   if nm.endswith('junction_events.csv.gz'):
    f=io.TextIOWrapper(gzip.GzipFile(fileobj=tar.extractfile(it)),encoding='utf-8-sig')
    next(f)
    for ln in f:
     if ',I109,' not in ln and ',I048,' not in ln:continue
     sec,j,aid,tid=ln.strip().split(',')
     if j=='I109' and tid in walks:atj.add(tid)
     if 41400<=float(sec)<46800:
      events[j]+=1
      if j=='I109':allj.add(tid)
      if j=='I048':both.add(tid)
    assert events['I109']==rec['I109_sum'] and events['I048']==rec['I048_sum']
    break
  assert walks
  r={k:rec[k] for k in ['rep','date','wd','seed']}
  for label,subset in [('lunch',set(walks)),('via_I109',atj)]:
   times=sorted(walks[t][0] for t in subset)
   r.update({label+'_N':len(times),label+'_seconds_sum':sum(times),label+'_mean_s':avg(times),label+'_mean_m':avg([walks[t][1] for t in subset]),label+'_p90_s':times[math.ceil(.9*len(times))-1] if times else None,label+'_to_2':sum(walks[t][3]=='B032' for t in subset)})
  r['unique_I109']=len(allj);r['unique_I048']=len(both);r['via_both']=len(both&allj)
  raw.append(r)
  if d==1 and rec['rep']==1:
   save('inputs/rep1d1_walks.csv',[dict(trip=t,duration_s=v[0],length_m=v[1],origin=v[2],dest=v[3],depart=v[4],via_I109=int(t in atj)) for t,v in walks.items()])
  print(rec['rep'],d,len(walks),len(atj),len(allj),len(both&allj),flush=True)
  save('walks.csv',raw)
