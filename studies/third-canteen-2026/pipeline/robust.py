import trial as t
from pathlib import Path
import xml.etree.ElementTree as E
import csv
main=list(csv.DictReader(open('output/metrics.csv',encoding='utf-8-sig')))
orig=next(v for v in main if v['scenario']=='B' and v['share_pct']=='40')
rows=[]
for sc,k,delta in [('D','eastWalk',-5),('D','eastWalk',1),('D','eastWalk',5),('D','eastWalk',15),('C','sideOpen',10),('C','sideOpen',25)]:
 xml=E.parse('model/combined.net.xml')
 lane=xml.find(f"edge[@id='{k}']/lane")
 a=float(lane.get('length'));lane.set('length',str(round(a+delta,2)))
 suffix=('%+d'%delta)+'m'
 t.mod=Path(f'model/{sc}{suffix}.net.xml').resolve();xml.write(t.mod,encoding='utf-8',xml_declaration=True)
 t.new=t.parse(t.mod);t.choose[sc]=t.shortest(t.new,sc)
 r=t.run(sc,40,suffix);assert r['input_sha']==orig['input_sha']
 rows.append(dict(link=k,adjust_m=delta,base_len=a,**r))
 t.save('output/robustness.csv',rows)
