"""Compare two assignments at identical canteen demand. Upper bound under B travel times."""
import os,gzip,re,sys,shutil,csv,statistics as st
from pathlib import Path
from extend import init,write,read,P
def load(f):
 with gzip.open(f,'rt',encoding='utf-8-sig') as data:return {x['id']:x for x in csv.DictReader(data)}
for rep in (1,2):
 t,tmp,folder=init(rep);target=P/'supplement'/folder.name
 base=load(target/'F10/journeys.csv.gz')
 k=int(next(x for x in read(folder/'metrics.csv') if x['scenario']=='B' and x['share_pct']=='40')['to_new'])
 rows=[]
 for scene,share,name in [('B',100,'All3'),('B',40,'RankB'),('C',40,'RankC'),('D',40,'RankD')]:
  r=t.run(scene,share,name)
  src=tmp/'output'/(scene+str(share)+name)
  assert r['walks']==r['completed'] and not r['warnings']
  out=target/name;out.mkdir(exist_ok=True)
  for f in ('flow.csv','edge.csv'):shutil.copyfile(src/f,out/f)
  for f in ('info.xml.gz','track.xml.gz','walk.rou.xml','journeys.csv'):
   data=gzip.open(src/f,'rb').read() if f.endswith('gz') else (src/f).read_bytes()
   data=re.sub(b'<!--.*?-->',b'',data,flags=re.S); assert b'/Users/' not in data
   (out/(f if f.endswith('gz') else f+'.gz')).write_bytes(gzip.compress(data,compresslevel=5,mtime=0))
  info=load(out/'journeys.csv.gz')
  assert set(info)==set(base)
  if name=='All3':
   ranked=sorted(info,key=lambda i:(float(info[i]['seconds'])-float(base[i]['seconds']),i))
   best=set(ranked[:k])
   for x in t.people:x['u']=0 if x['key'] in best else 1
  else:
   assert {i for i in info if info[i]['to_site']=='NEW'}==best
  diffs=[float(base[i]['seconds'])-float(info[i]['seconds']) for i in info if info[i]['to_site']=='NEW']
  rows.append(dict(r,scenario=name,faster=sum(y>0 for y in diffs),slower=sum(y<0 for y in diffs),min_gain=min(diffs)))
 assert len({x['input_sha'] for x in rows[1:]})==1
 write(target/'preferences.csv',rows)
