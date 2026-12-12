from pathlib import Path
import numpy as np,os,sys,xml.etree.ElementTree as E,subprocess,json,math
from survey import f,g,anchors
S=Path(os.environ['S']);P=Path(__file__).parent; os.chdir(P);folder=Path('model');folder.mkdir(exist_ok=True)
sys.path.insert(0,str(S/'src'))
from geometry import utm
def ll(x,y):
 lon,lat=113.399,23.05
 for _ in range(6):
  u,v=utm(lon,lat,49);lon+=(x+745356.47-u)/102500;lat+=(y+2550422.70-v)/110760
 return round(lon,8),round(lat,8)
polys={}
def poly(k,points,dorm=False):
 coords=(g(points)+[5,24] if dorm else f(points)+[2,9])
 polys[k]=coords.round(2).tolist();print(k,np.round(coords.min(0)),np.round(coords.max(0)))
poly('West',[(587,704),(642,548),(657,563),(653,571),(668,576),(703,612),(681,668),(687,670),(669,721),(664,719),(660,730)])
poly('East',[(674,559),(742,559),(864,681),(837,722)])
for k,v in {
'D2':[(1165,368),(1225,368),(1249,363),(1263,360),(1272,402),(1230,412),(1165,412)],
'D1':[(1295,353),(1357,310),(1382,346),(1320,390)],
'D3':[(1165,494),(1225,494),(1262,486),(1270,527),(1231,537),(1165,537)],
'D4':[(1285,474),(1335,441),(1360,478),(1310,512)],
'D5':[(1438,483),(1470,448),(1514,489),(1483,524)],
'D6':[(1536,504),(1593,525),(1576,568),(1520,548)]}.items():poly(k,v,True)
nodes={'rampMid':(470.21,995.22),'forecourt':(518,1004),'f1':(489,1040),'f2':(476,1018),'hall':(482,1032),'food':(479,1035),'east':(545,1050),'west1':(445,1052),'dNW':(749,1222),'dSW':(747,1175),'dA':(794,1222),'dB':(842,1237),'dC':(827,1171),'dD':(897,1172),'dE':(964,1158),'dLink':(828,1147)}
edges=[]
def edge(k,a,b,*pts):edges.append([k,a,b,pts])
edge('1044419956','9610342955','rampMid')
edge('rampHigh','rampMid','3599307462')
edge('walkBase','3121653630','forecourt',(524,995))
edge('walkPlaza','forecourt','f1',(505,1021))
edge('access1','f1','hall')
edge('sideOpen','rampMid','f2')
edge('access2','f2','hall')
edge('finalFood','hall','food')
edge('eastWalk','2610862565','forecourt',(594,1011),(565,1014),(543,1009))
edge('eastDoor','forecourt','east',(527,1026))
edge('westDoor','9610342954','west1',(430,1043))
edge('westFoyer','west1','hall',(456,1047))
edge('dormNorth','e_road_south','dNW',(746,1263))
edge('dormWest','dNW','dSW')
edge('dormSouth','dSW','3121645735',(738,1154))
edge('dormWalk1','dNW','dA')
edge('dormWalk2','dA','dB',(835,1222))
edge('dormWalk3','dSW','dC',(755,1154),(824,1154))
edge('dormWalk4','dC','dD',(843,1163),(875,1163))
edge('dormWalk5','dD','dE',(937,1149),(952,1149))
edge('dormWalk6','dC','dLink')
edge('dormWalk7','dLink','13484043157',(836,1132))
for i in range(1,7):
 k='D'+str(i); xy=np.mean(polys[k],axis=0);nodes[k]=tuple(xy);edge('home'+k,['dB','dA','dSW','dC','dD','dE'][i-1],k)
old=S/'scut_campus_ped.net.xml';root=E.parse(old)
oldxy={e.get('id'):(float(e.get('x')),float(e.get('y'))) for e in root.findall('junction')}
xy={**oldxy,**nodes}
nod=E.Element('nodes');edg=E.Element('edges')
for k,(x,y) in nodes.items():E.SubElement(nod,'node',id=k,x=f'{x:.2f}',y=f'{y:.2f}',type='priority')
geom={}
for k,a,b,pts in edges:
 path=[xy[a],*pts,xy[b]]; geom[k]=path
 E.SubElement(edg,'edge',id=k,**{'from':a,'to':b},priority='1',numLanes='1',allow='pedestrian',speed='2.78',width='2',spreadType='center',shape=' '.join('%.2f,%.2f'%p for p in path))
for tree,fn in [(nod,'new.nod.xml'),(edg,'new.edg.xml')]:
 E.indent(tree);E.ElementTree(tree).write(folder/fn,encoding='utf-8',xml_declaration=True)
cmd=['netconvert','-s',str(old),'-n','model/new.nod.xml','-e','model/new.edg.xml','--offset.disable-normalization','true','--walkingareas','true','-o','model/combined.net.xml']
with open('netlog','w') as log:subprocess.run(cmd,stdout=log,stderr=log,check=True)
a=E.parse('model/combined.net.xml');print(a.find('location').attrib)
for n in a.findall('junction'):
 if n.get('id') in nodes:assert math.dist((float(n.get('x')),float(n.get('y'))),nodes[n.get('id')])<.1
geo=[];osm=E.Element('osm',version='0.6',generator='SCUT-studio',upload='never');od={};ways=[]
def add(k,kind,coords,props):
 pts=[ll(*p) for p in coords]
 if kind=='Polygon':pts.append(pts[0])
 geo.append(dict(type='Feature',properties=dict(ref=k,**props),geometry=dict(type=kind,coordinates=[pts] if kind=='Polygon' else pts)))
 for p in pts:
  if p not in od:od[p]=str(-1-len(od))
 ways.append((k,kind,pts,props))
for k,poly in polys.items():add(k,'Polygon',poly,{'source':'plan 2025-03 registered estimate','building':'dormitory' if k.startswith('D') else 'yes'})
for k,line in geom.items():add(k,'LineString',line,{'highway':'footway','scenario':'C' if k in ('sideOpen','access2') else 'D' if k=='eastWalk' else 'B+C+D','source':'study hypothesis'})
for (lon,lat),i in od.items():E.SubElement(osm,'node',id=i,lon=str(lon),lat=str(lat),version='1')
for j,(k,kind,pts,props) in enumerate(ways):
 way=E.SubElement(osm,'way',id=str(-1001-j),version='1')
 for p in pts:E.SubElement(way,'nd',ref=od[p])
 for key,v in dict(ref=k,**props).items():E.SubElement(way,'tag',k=key,v=v)
E.indent(osm);E.ElementTree(osm).write('model/plan-overlay.osm',encoding='utf-8',xml_declaration=True)
Path('model/plan.geojson').write_text(json.dumps(dict(type='FeatureCollection',features=geo)))
Path('model/geometry.json').write_text(json.dumps(dict(polys=polys,nodes=nodes,paths=geom)))
print('fit RMS (not survey precision)',np.sqrt(np.mean(np.sum((f(anchors[:15,:2])+[2,9]-anchors[:15,2:])**2,1))),np.sqrt(np.mean(np.sum((g(anchors[14:,:2])+[5,24]-anchors[14:,2:])**2,1))))
