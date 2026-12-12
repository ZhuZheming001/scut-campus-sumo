"""Read existing SUMO outputs to compare destination choice with entrance choice."""
from pathlib import Path
import csv, gzip, statistics as st, xml.etree.ElementTree as et
from collections import Counter
here=Path(__file__).resolve().parent
def trips(d):
    raw=d/'journeys.csv'
    with (raw.open(encoding='utf-8-sig') if raw.exists() else gzip.open(str(raw)+'.gz','rt',encoding='utf-8-sig')) as f:
        return {r['id']:r for r in csv.DictReader(f)}
def hhmmss(s):
    s=int(float(s))
    return f'{s//3600:02}:{s//60%60:02}:{s%60:02}'
def write(name,rows):
    with (here/'supplement'/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
edges={e.get('id'):{e.get('from'),e.get('to')} for e in et.parse(here/'model/combined.net.xml').findall('edge') if not e.get('function')}
nodes={'9610342955':'I109','3121653630':'I048'}
totals=[]; examples=[]; shifts=[]
for rep in ('rep01','rep02'):
    sub=here/'supplement'/rep
    dirs=[sub/'F10',here/rep/'B40',here/rep/'C40',sub/'RankC']
    f,b,c,r=map(trips,dirs)
    assert f.keys()==b.keys()==c.keys()==r.keys()
    assert all(len({(g[i]['depart'],g[i]['from_site']) for g in (f,b,c,r)})==1 and b[i]['to_site']==c[i]['to_site'] for i in f)
    side=[i for i in f if c[i]['door']=='sideOpen']
    assert all(b[i]['door']=='walkPlaza' for i in side)
    gain=lambda i:float(f[i]['seconds'])-float(b[i]['seconds'])
    rankmin=min(float(f[i]['seconds'])-float(r[i]['seconds']) for i in r if r[i]['to_site']=='NEW')
    for group,idx in [('side',side),('C_dorm',[i for i in side if c[i]['from_site'] not in ('B070','B071')])]:
        m=[st.mean(float(g[i]['seconds']) for i in idx) for g in (f,b,c)]
        totals.append(dict(rep=rep,group=group,n=len(idx),original_s=round(m[0],3),ground_s=round(m[1],3),side_s=round(m[2],3),ground_minus_side_s=round(m[1]-m[2],3),side_minus_original_s=round(m[2]-m[0],3),side_slower_than_original=sum(float(c[i]['seconds'])>float(f[i]['seconds']) for i in idx),max_ground_gain_s=max(map(gain,idx)),rank_min_gain_s=rankmin,rank_selected=sum(r[i]['to_site']=='NEW' for i in idx)))
    for label,d,g in zip(('F10','B40','C40'),dirs,(f,b,c)):
        cnt=Counter()
        with gzip.open(d/'track.xml.gz') as file:
            for _,p in et.iterparse(file):
                if p.tag!='person': continue
                pid=p.get('id');row=g[pid]
                path=p[0].get('edges').split()
                times={}
                for left,right,sec in zip(path,path[1:],map(float,p[0].get('exitTimes').split())):
                    common=edges[left]&edges[right]
                    if len(common)!=1:continue
                    node=nodes.get(next(iter(common)))
                    if not node:continue
                    times[node]=hhmmss(sec)
                    if 44100<=sec<44400: cnt[node,row['to_site']=='NEW']+=1
                if rep=='rep01' and pid in ('agent2184_t002','agent5693_t003'):
                    examples.append(dict(rep=rep,scenario=label,trip=pid,origin=row['from_site'],meal=row['to_site'],start=hhmmss(row['depart']),I109=times.get('I109',''),I048=times.get('I048',''),seconds=row['seconds'],metres=row['metres'],door=row['door']))
                p.clear()
        with (d/'flow.csv').open(encoding='utf-8-sig') as fp:
            check=next(x for x in csv.DictReader(fp) if x['start']=='12:15')
        for node in nodes.values():
            x,y=cnt[node,False],cnt[node,True]
            assert x+y==int(check[node])
            shifts.append(dict(rep=rep,scenario=label,node=node,old_meals=x,third_meal=y,passes=x+y))
write('access.csv',totals)
write('examples.csv',examples)
write('shifts.csv',shifts)
