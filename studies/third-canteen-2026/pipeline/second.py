import os,sys,subprocess,shutil
from pathlib import Path
P=Path(__file__).resolve().parent;os.chdir(P)
d=P/'second';(d/'inputs').mkdir(parents=True,exist_ok=True)
(d/'model').mkdir(exist_ok=True);shutil.copyfile(P/'model/combined.net.xml',d/'model/combined.net.xml')
s=Path('baseline.py').read_text()
s=s[:s.index('for rec in data:')]+"for rec in data:\n if rec['rep']!=2 or rec['date']!='2026-11-16':continue\n"+s.split('for rec in data:')[1].lstrip('\n').replace("if d==1 and rec['rep']==1:","if d==1 and rec['rep']==2:")
for k,code in [('baseline',s),('rerun',Path('rerun.py').read_text()),('trial',Path('trial.py').read_text()),('robust',Path('robust.py').read_text())]:
 code=code.replace('rep01/day_01','rep02/day_01').replace('rep1d1_walks','rep2d1_walks').replace('20261116','20261117') if k!='baseline' else code.replace('rep1d1_walks','rep2d1_walks')
 (d/(k+'.py')).write_text(code)
 subprocess.run([sys.executable,k+'.py'],cwd=d,check=True)
