"""Recount peak turns and travel-time differences from the archived, simulated trips."""
import csv,gzip,os,xml.etree.ElementTree as et,statistics as st,collections as co,math
from pathlib import Path
here=Path(__file__).resolve().parent;os.chdir(here)
def save(p,rows):
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def trips(folder):
 plain=folder/'journeys.csv'
 with (open(plain,encoding='utf-8-sig') if plain.is_file() else gzip.open(str(plain)+'.gz','rt',encoding='utf-8-sig')) as f:return {x['id']:x for x in csv.DictReader(f)}
def category(k):
 if k.startswith('D'):return 'phase2'
 i=int(k[1:])
 if i<=17:return 'C_dorm'
 if 23<=i<=25:return 'E_dorm'
 if i in [70,71]:return 'sports_west'
 if 26<=i<=30:return 'A'
 if 34<=i<=48:return 'B'
 return k
net={e.get('id'):{e.get('from'),e.get('to')} for e in et.parse('model/combined.net.xml').findall('edge') if not e.get('function')}
for rep in ('rep01','rep02'):
 supp=Path('supplement')/rep
 base=trips(supp/'F10');ground=trips(Path(rep)/'B40')
 assert set(base)==set(ground)
 groups=co.defaultdict(list)
 for i,a in base.items():
  b=ground[i];assert all(a[k]==b[k] for k in ('depart','added','from_site'))
  if b['to_site']=='NEW':
   for tag in ['all_changed',category(b['from_site']),'added_'+b['added']]:groups[tag].append(float(a['seconds'])-float(b['seconds']))
  else:assert a['seconds']==b['seconds']
 stats=[]
 for k,l in groups.items():
  stats.append(dict(origin=k,number=len(l),faster=sum(i>0 for i in l),slower=sum(i<0 for i in l),same=sum(i==0 for i in l),mean_saved_s=round(st.mean(l),3),median_saved_s=st.median(l),total_saved_s=sum(l)))
 save(supp/'benefit.csv',stats)
 rows=[];turns=[];use=[]
 for sc in ['F10','B40','C40','D40','E40','E40plus1']:
  d=(supp if sc.startswith(('F','E')) else Path(rep))/sc
  j=trips(d);hits=co.Counter();cross=co.Counter();use_portal=co.Counter()
  with gzip.open(d/'track.xml.gz','rb') as f:
   for _,x in et.iterparse(f):
    if x.tag!='person':continue
    pid=x.get('id');t=j[pid];orig=category(t['from_site'])
    use_portal[t['door'],orig]+=1
    path=x[0].get('edges').split();exits=map(float,x[0].get('exitTimes').split())
    for a,b,when in zip(path,path[1:],exits):
     if not (44100<=when<44400):continue
     common=net[a]&net[b]
     if len(common)!=1:continue
     node={'9610342955':'I109','3121653630':'I048','2610862565':'I028'}.get(next(iter(common)))
     if not node:continue
     hits[node,t['to_site'],t['added'],orig]+=1;cross[node,a,b]+=1
    x.clear()
  ref=next(x for x in csv.DictReader(open(d/'flow.csv',encoding='utf-8-sig')) if x['start']=='12:15')
  for n in ['I109','I048','I028']:assert sum(v for k,v in hits.items() if k[0]==n)==int(ref[n])
  for (n,to,added,o),ct in sorted(hits.items()):rows.append(dict(scene=sc,node=n,destination=to,added=added,origin=o,passes=ct))
  for (n,a,b),ct in sorted(cross.items()):turns.append(dict(scene=sc,node=n,entry_edge=a,exit_edge=b,passes=ct))
  for (portal,o),ct in sorted(use_portal.items()):use.append(dict(scene=sc,portal=portal,origin=o,n=ct))
 save(supp/'peak.csv',rows);save(supp/'turns.csv',turns);save(supp/'portal.csv',use)
