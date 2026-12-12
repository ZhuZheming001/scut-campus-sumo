import os,math,json,csv
from pathlib import Path
r=json.load(open(os.environ['S']+'/output/campus_registry.json'));g=json.load(open('model/geometry.json'));pt={p['id']:p['xy'] for p in r['points']};pt.update(g['nodes'])
roads={p['id']:p['shape'] for p in r['roads']};paths=g['paths']
out=Path('maps');out.mkdir(exist_ok=True)
ink='#182F38';red='#C33E20';blue='#246276';paper='#F6F5EF';bld='#D4D9D6'
def geo(name,w,h,cx,cy,wide,mode='local',sc='B'):
 z=w/wide;view=lambda x,y:(round(w/2+(x-cx)*z,2),round(h/2-(y-cy)*z,2))
 svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="PingFang SC, sans-serif"><rect width="100%" height="100%" fill="{paper}"/>']
 def line(ll,c,t,fill='none',op=1,close=False):
  a=[view(*p) for p in ll]
  if min(x for x,y in a)>w+10 or max(x for x,y in a)<-10 or min(y for x,y in a)>h+10 or max(y for x,y in a)<-10:return
  s=' '.join(f'{x},{y}' for x,y in a)
  if close:s+=' '+s.split()[0]
  svg.append(f'<polyline points="{s}" fill="{fill}" stroke="{c}" stroke-width="{t:.2f}" stroke-linejoin="round" stroke-linecap="round" opacity="{op}"/>')
 def text(x,y,s,sz=23,c=ink,a='middle',halo=paper):
  X,Y=view(x,y)
  for attr in [f'fill="none" stroke="{halo}" stroke-width="{sz*.31:.2f}" stroke-linejoin="round"',f'fill="{c}"']:
   svg.append(f'<text x="{X}" y="{Y+sz*.34}" text-anchor="{a}" font-weight="600" font-size="{sz}" {attr}>{s}</text>')
 def point(a,b,s,sz=23,c=ink,align='middle'):
  v=pt[a] if isinstance(a,str) else a;X,Y=view(*v);line([v,b],c,1.7)
  svg.append(f'<circle cx="{X}" cy="{Y}" r="{sz*.28:.2f}" stroke="{paper}" stroke-width="2.2" fill="{c}"/>')
  text(*b,s,sz,c,align)
 for p in r['points']:
  if not p.get('polygons'):continue
  for poly in p['polygons']:
   color=('#DCE4D6' if any(n in p['label'] for n in ['球场','田径场']) else '#D4E2E4' if '游泳' in p['label'] else bld) if poly.get('role')!='inner' else paper
   line(poly['xy'],'#BAC6C2',.95,color,1,True)
 for k,a in roads.items():line(a,'#A0B0AE',1.6 if mode!='local' else 3.3)
 if sc!='A':
  for k,a in g['polys'].items():line(a,'#BC5B41',1.5,'#EBB29C' if k!='East' else '#E7D6C3',1,True)
  for k,a in paths.items():
   if k in ['sideOpen','access2','eastWalk']:continue
   if mode!='local':line(a,red,2)
 if mode in ['flow','intro']:
  cf='A0' if sc=='A' else 'B40';cnt={l['edge']:int(l['n']) for l in csv.DictReader(open('output/'+cf+'/edge.csv',encoding='utf-8-sig'))}
  for k,n in sorted(cnt.items(),key=lambda a:a[1]):
   a=(paths if sc!='A' and k in paths else roads).get(k)
   if a:line(a,red if n>1100 else blue,1.1+14*(n/6000)**.69,op=.86)
 if mode=='flow':
  for k,b,s in [('I109',(680,1080),'坡底  I109'),('B031',(110,698),'一饭'),('B032',(178,1195),'二饭')]:point(k,b,s,27,ink)
  text(750,520,'教学区',30);text(155,995,'生活区',29)
 if mode=='zone':
  for k,b,s in [('food',(365,1187),'第三食堂'),('east',(648,1120),'服务用房'),('D3',(842,1081),'研究生宿舍二期'),('B024',(809,1395),'宿舍一期'),('I109',(639,889),'天桥坡底')]:point(k,b,s,25,red if k in ['D3','food'] else ink)
  text(213,974,'生活区',26);text(632,737,'教学区',26);text(436,753,'体育馆',22)
 if mode=='local':
  for k in ['354158222','1044419956','rampHigh']:line(paths.get(k,roads.get(k)),blue,8)
  for k in ['255393065#5','255393065#6','255393065#7','1044419955']:line(roads[k],blue,4.8)
  if sc!='A':
   for k in ['walkBase','walkPlaza','access1','finalFood','westDoor','westFoyer']:line(paths[k],red if sc=='B' else blue,6.8)
   if sc in ['C','D','CD']:
    for k in (['sideOpen','access2','finalFood'] if 'C' in sc else [])+(['eastWalk'] if 'D' in sc else []):
     line(paths[k],paper,14);line(paths[k],red,8.5)
   text(465,1076,'第三食堂',25);text(535,1071,'服务用房',22)
   point('f1',(516,1045),'一层入口',21,ink)
   if 'C' in sc:point('f2',(431,1014),'二层入口',22,red)
   if 'D' in sc:point((565,1014),(590,1033),'东侧步道',21,red)
  point('I109',(566,947),'坡底  I109',24)
  point('I048',(571,971),'相邻  I048',23)
  point('I028',(624,1023 if 'D' not in sc else 1058),'东岔  I028',22)
  text(426,982,'天桥斜坡',22,blue)
  text(409,956,'网球场',20,'#58716F')
 if mode!='intro':
  text(cx+wide*.454,cy+(.448*h)/z,'N ↑',20,ink)
  unit=50 if mode=='local' else 100;x=cx-.455*wide;y=cy-.447*h/z
  line([(x,y),(x+unit,y)],ink,3);text(x+unit/2,y+16/z,f'{unit} m',17)
 svg.append('</svg>');(out/(name+'.svg')).write_text('\n'.join(svg))
geo('cover',800,780,520,942,905,'intro','B')
geo('old',920,665,496,882,1160,'flow','A')
geo('future',1080,790,548,1065,1035,'zone','B')
geo('location',1100,704,515,1028,328,'local','A')
for sc in ['B','C','D','CD']:geo(sc,1100,704,515,1028,306,'local',sc)
from xml.etree import ElementTree as ET
def routepic():
 d=ET.parse('output/A0/walk.rou.xml').find("person[@id='agent2184_t002']/walk").get('edges').split()
 sel=[roads[k] for k in d]
 a,b=sel[-1];L=math.dist(a,b);sel[-1]=[a,[a[j]+(b[j]-a[j])*3.903173472472024/L for j in (0,1)]]
 a,b=sel[0];L=math.dist(a,b);sel[0]=[[a[j]+(b[j]-a[j])*9.62/L for j in (0,1)],b]
 globals()['casewalk']=sel
geo_src=Path('maps.py').read_text().split("geo('cover'")[0]
geo_src=geo_src.replace(" if mode=='zone':", """ if mode=='single':
  for a in casewalk:line(a,red,9)
  point('B028',(690,867),'A3 教学楼',26,ink)
  point('B032',(233,1157),'第二食堂',26,ink)
  point('I109',(631,1054),'坡底  I109',26,ink)
  text(387,972,'天桥',24,blue)
 if mode=='zone':""")
exec(geo_src)
routepic();geo('walk',940,650,476,990,635,'single','A')
