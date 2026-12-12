from pathlib import Path
import os,sys,collections
P=Path(__file__).resolve().parents[1]
os.environ['S']=str(P.parents[1])
os.chdir(P)
code=(P/'pipeline/maps.py').read_text().split("geo('cover'")[0]
code=code.replace("if mode!='local':line(a,red,2)","if mode!='local':line(a,'#A0B0AE',1.5)")
code=code.replace(" if mode=='flow':",""" if mode=='delta':
  def weights(path):return {r['edge']:int(r['n']) for r in csv.DictReader(open(path+'/edge.csv',encoding='utf-8-sig'))}
  b=weights('rep01/B40');a=weights('supplement/rep01/F10')
  for k in sorted(a.keys()|b.keys(),key=lambda e:(abs(b.get(e,0)-a.get(e,0)),e)):
   diff=b.get(k,0)-a.get(k,0)
   if abs(diff)<200:continue
   line(paths.get(k,roads.get(k)),red if diff>0 else blue,2.5+min(17,abs(diff)/230),op=.92)
  point('food',(398,1151),'三饭前场   +6,238',28,red)
  point((388,1013),(216,962),'北天桥   −2,227',27,blue)
  point((367,649),(230,558),'南天桥   −2,919',27,blue)
  point((620,977),(731,1096),'东岔来向   +2,490',27,red)
  text(698,681,'教学区',28,ink)
  text(114,816,'生活区',27,ink)
 if mode=='flow':""")
exec(code)
geo('lunch_delta',1000,750,455,855,928,'delta','B')
