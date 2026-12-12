"""Supplementary fixed-network comparisons. Requires Python 3.11+ and SUMO 1.28.0."""
from pathlib import Path
import os,sys,importlib.util,shutil,subprocess,csv,gzip,re,xml.etree.ElementTree as ET,hashlib
P=Path(__file__).resolve().parent
os.environ.setdefault('S', str(P.parents[1]))
def read(f):
 with open(f,encoding='utf-8-sig') as t:return list(csv.DictReader(t))
def write(f,rows):
 with f.open('w',encoding='utf-8-sig',newline='') as t:
  w=csv.DictWriter(t,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
def init(rep):
 folder=P/f'rep{rep:02}';tmp=P/'runs'/f'extra{rep}';tmp.mkdir(exist_ok=True,parents=True)
 for name,folder2 in [('inputs',folder),('model',P)]:shutil.copytree(folder2/name,tmp/name,dirs_exist_ok=True)
 code=(P/'pipeline/trial.py').read_text()
 code=code.replace("R=Path(os.environ['R'])","R=Path('.')").replace("old=parse(base);","old=parse(base) if base.exists() else {};")
 code=code[:code.index('seen=set()')]+'seen=set(range(11900,17900))\n'+code[code.index('template=E.parse('):]
 if rep==2:code=code.replace('rep1d1_walks','rep2d1_walks').replace('seed=20261116','seed=20261117')
 code=code.replace("side=='D'","side in ('D','E')").replace("side=='C'","side in ('C','E')")
 (tmp/'trial.py').write_text(code)
 spec=importlib.util.spec_from_file_location('extra'+str(rep),tmp/'trial.py');t=importlib.util.module_from_spec(spec);spec.loader.exec_module(t)
 return t,tmp,folder
def run(rep):
 t,tmp,folder=init(rep);cohort=t.people;rows=[]
 ref=next(r for r in read(folder/'metrics.csv') if r['scenario']=='B' and r['share_pct']=='40')
 target=P/'supplement'/folder.name;target.mkdir(exist_ok=True,parents=True)
 for label,extra,share,combo,delta in [('F00',False,0,False,0),('F10',True,0,False,0),('F01',False,40,False,0),('E40',True,40,True,0),('E40plus1',True,40,True,1)]:
  t.people=cohort if extra else [x for x in cohort if not x['extra']]
  scene='E' if combo else 'B'
  if delta:t.mod=tmp/'model/D+1m.net.xml';t.new=t.parse(t.mod)
  t.choose[scene]=t.shortest(t.new,scene)
  r=t.run(scene,share,label)
  assert not r['warnings'] and r['completed']==len(t.people)
  r.update(roster=23348 if extra else 18700,scenario=label)
  if combo:assert r['input_sha']==ref['input_sha']
  rows.append(r)
  src=tmp/'output'/(scene+str(share)+label)
  out=target/label;out.mkdir(exist_ok=True)
  for fname in ('flow.csv','edge.csv'):shutil.copyfile(src/fname,out/fname)
  for fname in ('journeys.csv','info.xml.gz','track.xml.gz','walk.rou.xml'):
   buf=gzip.open(src/fname,'rb').read() if fname.endswith('.gz') else (src/fname).read_bytes()
   buf=re.sub(b'<!--.*?-->',b'',buf,flags=re.S);assert b'/Users/' not in buf
   (out/(fname if fname.endswith('gz') else fname+'.gz')).write_bytes(gzip.compress(buf,compresslevel=5,mtime=0))
 rows.insert(3,dict(ref,scenario='F11_B40'))
 write(target/'metrics.csv',rows)
if __name__=='__main__':
 for rep in (1,2):run(rep)
