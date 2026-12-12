import csv, math, json,os,sys,subprocess,time,heapq,random,statistics as st,collections as co,hashlib,gzip,tarfile
from pathlib import Path
import xml.etree.ElementTree as E
P=Path(__file__).parent;os.chdir(P)
S=Path(os.environ['S']);R=Path(os.environ['R']);base=S/'scut_campus_ped.net.xml';mod=Path('model/combined.net.xml').resolve()
seed=20261116
def save(path,rows):
 with open(path,'w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
def parse(fn):
 e={}
 for v in E.parse(fn).findall('edge'):
  if v.get('function') or v.find('lane').get('allow')!='pedestrian':continue
  e[v.get('id')]=(v.get('from'),v.get('to'),float(v.find('lane').get('length')))
 return e
old=parse(base);new=parse(mod)
base_info={r['trip']:r for r in csv.DictReader(open('inputs/rep1d1_walks.csv',encoding='utf-8-sig'))}
seen=set()
with tarfile.open(R/'rep01/day_01.tar.gz') as archive:
 for r in csv.DictReader(__import__('io').TextIOWrapper(gzip.GzipFile(fileobj=archive.extractfile('output/run_01/journey_ledger.csv.gz')),encoding='utf-8')):
  if r['group']=='E_student':seen.add(int(r['agent'][5:]))
assert seen==set(range(11900,17900)),len(seen)
template=E.parse('inputs/lunch.rou.xml')
types=[E.tostring(t,encoding='unicode').strip() for t in template.findall('vType')]
people={};students={}
for p in template.findall('person'):
 tid=p.get('id');num=int(tid[5:].split('_')[0]);r=base_info[tid]
 assert num not in students
 students[num]=tid
 route=p[0].get('edges').split()
 people[tid]=dict(key=tid,num=num,dep=int(p.get('depart')),speed=p.get('type'),orig=r['origin'],dest=r['dest'],first=route[0],pos=float(p.get('departPos')),last=route[-1],end=float(p[0].get('arrivalPos')),path=route,extra=False)
del template
roster=random.Random(4650).sample(sorted(seen),4648)
for idx,n in enumerate(roster):
 if n not in students:continue
 src=people[students[n]];key='plus%04d'%idx
 v=dict(src,key=key,extra=True)
 if src['orig'] in ['B023','B024','B025']:
  v.update(orig='D'+str(idx%6+1),first='homeD'+str(idx%6+1),pos=new['homeD'+str(idx%6+1)][2]-.2)
 people[key]=v
# Same departure, OD allocation, speed and identity across the B/C pair. Existing users keep routes unless an endpoint changes.
def lottery(key):return int(hashlib.sha256(('scut-lunch-v1/'+key).encode()).hexdigest()[:12],16)/16**12
for q in people.values():q['u']=lottery(q['key'])
people=sorted(people.values(),key=lambda q:(q['dep'],q['key']))
print('cohort',len(people),'from new dorm',sum(p['orig'].startswith('D') for p in people),flush=True)
def shortest(edges,side):
 graph=co.defaultdict(list);cache={}
 for k,(u,v,d) in edges.items():
  if k in ['eastWalk','access1','access2','finalFood','westFoyer','sideOpen','westDoor','eastDoor','walkPlaza','walkBase']:continue
  graph[u].append((v,k,d));graph[v].append((u,k,d))
 def solve(first,pos,last,end,meal):
  sig=(first,round(pos,4),last,round(end,4),meal)
  if sig in cache:return cache[sig]
  a,b,l=edges[first];heap=[(pos,a,[first]),(l-pos,b,[first])];heapq.heapify(heap)
  visited=set();best=(float('inf'),[])
  if first==last:best=(abs(pos-end),[first])
  while heap:
   d,n,path=heapq.heappop(heap)
   if n in visited or d>=best[0]:continue
   visited.add(n)
   links=[]
   if meal:
    if n=='3121653630':links=[['walkBase','walkPlaza','access1','finalFood']]
    if n=='9610342954':links=[['westDoor','westFoyer','finalFood']]
    if n=='2610862565' and side=='D':links=[['eastWalk','walkPlaza','access1','finalFood']]
    if n=='rampMid' and side=='C':links=[['sideOpen','access2','finalFood']]
    for seq in links:best=min(best,(d+sum(edges[k][2] for k in seq),path+seq))
   else:
    x,y,m=edges[last]
    if n in (x,y):best=min(best,(d+(end if n==x else m-end),path+[last]))
   for dest,k,w in graph[n]:
    if k in (first,last) or dest in visited:continue
    heapq.heappush(heap,(d+w,dest,path+[k]))
  assert best[1],sig
  cache[sig]=best[1]
  return best[1]
 return solve
choose={k:shortest(new,k) for k in ['B','C','D']}
def route(rec,scene,share):
 p=rec;dest=p['dest'];path=p['path'];pos=p['pos'];end=p['end']
 if scene=='A':return path,pos,end,dest
 a=p['first'];isNew=p['u']<share
 if isNew or p['orig'].startswith('D'):
  b='finalFood' if isNew else p['last']
  if isNew:end=new[b][2]-.1;dest='NEW'
  pos=min(pos,new[a][2])
  path=choose[scene](a,pos,b,end,isNew)
 elif '1044419956' in path:
  j=path.index('1044419956');assert j>0 and j<len(path)-1
  span=['1044419956','rampHigh']
  if path[j-1]=='354158222':span.reverse()
  path=path[:j]+span+path[j+1:]
 assert all(len(set(new[f][:2])&set(new[g][:2]))>=1 for f,g in zip(path,path[1:])),(p,path)
 return path,min(pos,new[path[0]][2]),min(end,new[path[-1]][2]),dest
def minute(k):return '%02d:%02d'%(k//12,(k%12)*5)
def run(scene,percent,suffix=''):
 label=scene+str(percent)+suffix;out=Path('output')/label;out.mkdir(exist_ok=True,parents=True);h=hashlib.sha256()
 pop=people if scene!='A' else [q for q in people if not q['extra']]
 byid={p['key']:p for p in pop};target={};net=old if scene=='A' else new;edgeCounts=co.Counter()
 with open(out/'walk.rou.xml','w') as f:
  print('<routes>',*types,sep='\n',file=f)
  for p in pop:
   path,pos,end,dest=route(p,scene,percent/100);tid=p['key'];target[tid]=dest
   h.update(str((tid,p['dep'],p['speed'],p['orig'],dest,pos,end)).encode())
   print(f'<person id="{tid}" depart="{p["dep"]}" type="{p["speed"]}" departPos="{pos}"><walk edges="{" ".join(path)}" arrivalPos="{end}"/></person>',file=f)
  print('</routes>',file=f)
 cmd=['sumo','-n',str(base if scene=='A' else mod.resolve()),'-r','walk.rou.xml','--begin','41400','--no-step-log','--seed',str(seed),'--pedestrian.model','nonInteracting','--tripinfo-output','info.xml.gz','--personroute-output','track.xml.gz','--vehroute-output','veh.xml','--vehroute-output.exit-times','--tripinfo-output.write-unfinished','true','--precision','3']
 t=time.monotonic()
 with open(out/'run.log','w') as f:subprocess.run(cmd,stdout=f,stderr=f,cwd=out,check=True)
 notes=(out/'run.log').read_text()
 if 'Warning' in notes:print(notes[:250])
 times={}
 with gzip.open(out/'info.xml.gz','rb') as f:
  for _,u in E.iterparse(f):
   if u.tag=='personinfo':
    m=u.find('walk');times[u.get('id')]=(float(m.get('arrival'))-float(m.get('depart')),float(m.get('routeLength')));u.clear()
 assert set(times)==set(target) and min(t[0] for t in times.values())>0
 bins=co.defaultdict(co.Counter);tag={'9610342955':'I109','3121653630':'I048','2610862565':'I028','3599307465':'I075','rampMid':'slope'}
 hits={};tabs=[];dur=[];ctr=co.Counter()
 with gzip.open(out/'track.xml.gz','rb') as f:
  for _,p in E.iterparse(f):
   if p.tag!='person':continue
   key=p.get('id');stg=p.find('walk');path=stg.get('edges').split();exits=list(map(float,stg.get('exitTimes').split()))
   assert len(path)==len(exits);edgeCounts.update(path)
   crossed=[]
   for a,b,sec in zip(path,path[1:],exits):
    common=set(net[a][:2])&set(net[b][:2])
    if len(common)!=1:continue
    nid=next(iter(common))
    if nid in tag:
     j=tag[nid];bins[j][int(sec//300)]+=1;crossed.append(j)
   portal=next((e for e in ['eastWalk','sideOpen','westDoor','walkPlaza'] if e in path),'old')
   ctr[portal]+=1
   rec=byid[key];secs,l=times[key]
   tabs.append(dict(id=key,added=int(rec['extra']),from_site=rec['orig'],to_site=target[key],depart=rec['dep'],seconds=secs,metres=l,door=portal,north=int('354158222' in path),I109=int('I109' in crossed),I048=int('I048' in crossed)))
   p.clear()
 assert len(tabs)==len(pop)
 save(out/'journeys.csv',tabs);save(out/'flow.csv',[dict(start=minute(k),**{p:bins[p][k] for p in tag.values()}) for k in range(138,156)])
 save(out/'edge.csv',[dict(edge=k,n=v) for k,v in edgeCounts.items()])
 r=dict(scenario=scene,share_pct=percent,roster=18700 if scene=='A' else 23348,walks=len(tabs),completed=len(times),to_new=sum(x=='NEW' for x in target.values()),side=ctr['sideOpen'],east=ctr['eastWalk'],north=sum(t['north'] for t in tabs),mean_s=round(st.mean(s for s,l in times.values()),3),mean_m=round(st.mean(l for s,l in times.values()),3),p90_s=sorted(s for s,l in times.values())[math.ceil(.9*len(times))-1],input_sha=h.hexdigest(),warnings=notes.count('Warning'))
 for j in tag.values():
  v,k=max((bins[j][i],i) for i in range(138,156));r[j]=v;r[j+'_time']=minute(k)
 print(label,{k:v for k,v in r.items() if k not in ['input_sha']},flush=True)
 return r
def compare(p,sc):
 def read(s):return {r['id']:r for r in csv.DictReader(open('output/'+s+str(p)+'/journeys.csv',encoding='utf-8-sig'))}
 b=read('B');c=read(sc);assert set(b)==set(c);ds=[]
 for k in b:
  assert all(b[k][j]==c[k][j] for j in ['added','from_site','to_site','depart'])
  ds.append(dict(id=k,orig=b[k]['from_site'],to=b[k]['to_site'],s_saved=float(b[k]['seconds'])-float(c[k]['seconds']),m_saved=round(float(b[k]['metres'])-float(c[k]['metres']),3),use_side=c[k]['door']in ['sideOpen','eastWalk']))
 if p==40:save('output/paired40'+sc+'.csv',ds)
 return [dict(share=p,scene=sc,group=k,n=len(a),faster=sum(d['s_saved']>0 for d in a),slower=sum(d['s_saved']<0 for d in a),saved_s=round(st.mean(d['s_saved'] for d in a),3),saved_m=round(st.mean(d['m_saved'] for d in a),3)) for k,a in [('all',ds),('newFood',[d for d in ds if d['to']=='NEW']),('side',[d for d in ds if d['use_side']]),('newDorm',[d for d in ds if d['orig'].startswith('D')])] if a]
if __name__=='__main__':
 runs=[run('A',0)];stats=[]
 for p in [40,20,60]:
  b=run('B',p);c=run('C',p);assert b['input_sha']==c['input_sha']
  d=run('D',p);assert d['input_sha']==b['input_sha'];runs.extend([b,c,d]);save('output/metrics.csv',runs);stats+=compare(p,'C')+compare(p,'D');save('output/paired.csv',stats)
 