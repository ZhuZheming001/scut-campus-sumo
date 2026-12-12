from pathlib import Path
import xml.etree.ElementTree as ET,tarfile,sys,os,csv,json,statistics,subprocess,resource,time,shutil
P=Path(__file__).parent
S=Path(os.environ.get('S',Path(__file__).resolve().parents[3]))
R=Path(os.environ.get('R',Path('local-archives')))
exe=shutil.which('sumo') or '/Library/Frameworks/EclipseSUMO.framework/EclipseSUMO/bin/sumo'
if sys.platform=="darwin":
 home=Path(exe).resolve().parent.parent
 os.environ["SUMO_HOME"]=str(home/"share/sumo")
 if not (home/"share/proj/proj.db").exists():
  pp=next(home.rglob("proj.db"),None)
  if pp: os.environ["PROJ_DATA"]=str(pp.parent)
W={r['trip']:r for r in csv.DictReader((P/'inputs/rep1d1_walks.csv').open(encoding='utf-8-sig'))}
routes=[];types=[];north=set()
with tarfile.open(R/'rep01/day_01.tar.gz') as t:
 f=t.extractfile('output/demand.rou.xml')
 it=ET.iterparse(f,events=('start','end'));_,root=next(it)
 for ev,e in it:
  if ev!='end' or e.tag not in ('person','vehicle','vType','flow','trip'): continue
  if e.tag=='vType' and e.attrib['id'].startswith('walk_'):types.append(ET.tostring(e,encoding='unicode').strip())
  if e.tag=='person' and e.get('id') in W:
   tid=e.get('id');dep=float(W[tid]['depart']);e.set('depart',str(int(dep)))
   assert len(e)==1 and e[0].tag=='walk'
   if '354158222' in e[0].get('edges').split():north.add(tid)
   routes.append((dep,tid,ET.tostring(e,encoding='unicode').strip()))
  root.clear()
assert len(routes)==len(W)
routes.sort()
with (P/'inputs/lunch.rou.xml').open('w') as f:
 print('<routes>',*types,sep='\n',file=f)
 for dep,tid,s in routes:print(s,file=f)
 print('</routes>',file=f)
cmd=[exe,'-n',str(S/'scut_campus_ped.net.xml'),'-r',str(P/'inputs/lunch.rou.xml'),'--begin','41400','--seed','20261116','--pedestrian.model','nonInteracting','--no-step-log','--tripinfo-output',str(P/'inputs/recheck.xml'),'--tripinfo-output.write-unfinished','true','--error-log',str(P/'inputs/recheck.log'),'--duration-log.statistics']
start=time.monotonic()
subprocess.run(cmd,check=True,stdout=(P/'inputs/recheck.stdout').open('w'))
elapsed=time.monotonic()-start
actual={}
for _,r in ET.iterparse(P/'inputs/recheck.xml'):
 if r.tag=='personinfo':
  w=r.find('walk');actual[r.get('id')]=float(w.get('arrival'))-float(w.get('depart'));r.clear()
assert set(actual)==set(W) and min(actual.values())>0
via=set(k for k in W if W[k]['via_I109']=='1')
diff=[abs(float(W[k]['duration_s'])-actual[k]) for k in W]
summary=dict(n=len(W),completed=len(actual),mean_s=statistics.mean(actual.values()),mean_abs_delta_s=statistics.mean(diff),max_abs_delta_s=max(diff),exact=sum(d==0 for d in diff),wall_s=elapsed,child_maxrss=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,os=sys.platform,via_I109=len(via),via_north=len(north),both=len(via&north),via_north_to_2=sum(W[k]['dest']=='B032' for k in north),n_warn=len((P/'inputs/recheck.log').read_text().splitlines()))
print(summary); (P/'recheck.json').write_text(json.dumps(summary,indent=2))
