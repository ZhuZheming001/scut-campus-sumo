"""Recalculate the matched comparisons using the included lunch inputs and SUMO 1.28.0."""
import shutil, csv,sys,subprocess,hashlib,os,importlib.util
from pathlib import Path
P=Path(__file__).resolve().parent
os.chdir(P)
if 'S' not in os.environ and (P.parents[1]/'scut_campus_ped.net.xml').is_file():
 os.environ['S']=str(P.parents[1])
if not shutil.which('sumo'):raise SystemExit('请把 SUMO 1.28.0 的 bin 加入 PATH。')
def read(p):
 with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def verify(f,g):
 ac=read(f);bc=read(g)
 assert len(ac)==len(bc),f
 for x,y in zip(ac,bc):
  for a,b in x.items():
   assert y[a]==b,(str(f),a,b,y[a])
for rep in [1,2]:
 src=P/('rep%02d'%rep);d=P/'runs'/src.name
 d.mkdir(parents=True,exist_ok=True)
 for name,folder in [('inputs',src),('model',P)]:shutil.copytree(folder/name,d/name,dirs_exist_ok=True)
 s=(P/'pipeline/trial.py').read_text()
 s=s.replace("S=Path(os.environ['S']);R=Path(os.environ['R'])","S=Path(os.environ.get('S','.'));R=Path('.')")
 s=s.replace('old=parse(base);','old=parse(base) if base.is_file() else {};')
 # The E1-E3 roster is a consecutive ID range checked in the full archive workflow.
 a=s.index('seen=set()');b=s.index('template=E.parse(')
 s=s[:a]+'seen=set(range(11900,17900))\n'+s[b:]
 s=s.replace("runs=[run('A',0)]","runs=[run('A',0)] if base.is_file() else []")
 if rep==2:s=s.replace('rep1d1_walks','rep2d1_walks').replace('seed=20261116','seed=20261117')
 (d/'trial.py').write_text(s)
 shutil.copyfile(P/'pipeline/robust.py',d/'robust.py')
 for script in ('trial.py','robust.py'):
  with (d/(script+'.log')).open('w') as log:subprocess.run([sys.executable,script],cwd=d,check=True,stdout=log)
 for key in ('metrics.csv','paired.csv','robustness.csv'):
  f=d/'output'/key
  if key=='metrics.csv' and read(f)[0]['scenario']!='A':
   assert read(f)==read(src/key)[1:],f
  else:verify(f,src/key)
 for dir in sorted((d/'output').iterdir()):
  if dir.is_dir():verify(dir/'flow.csv',src/dir.name/'flow.csv')
 print(src.name,'复跑一致，包含',len(read(d/'output/metrics.csv'))+len(read(d/'output/robustness.csv')),'个情景。原网 A 是否复算',read(d/'output/metrics.csv')[0]['scenario']=='A',flush=True)
