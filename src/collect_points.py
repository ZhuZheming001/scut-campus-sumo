#!/usr/bin/env python3
"""Build a sourced campus feature registry and eight-decimal point exports."""
import argparse
from collections import defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET
from geometry import utm, contains, project_on_shape


def tags(element):return {t.get('k'):t.get('v') for t in element.findall('tag')}


def join_rings(parts):
    parts=[list(p) for p in parts];result=[]
    while parts:
        ring=parts.pop(0)
        while ring[0]!=ring[-1]:
            for i,p in enumerate(parts):
                if p[0]==ring[-1]:ring+=p[1:];parts.pop(i);break
                if p[-1]==ring[-1]:ring+=p[-2::-1];parts.pop(i);break
            else:raise ValueError('Incomplete polygon relation')
        result.append(ring)
    return result


def center_area(points):
    cross=[a[0]*b[1]-b[0]*a[1] for a,b in zip(points,points[1:]+points[:1])]
    twice=sum(cross)
    if abs(twice)<1e-6:
        return [sum(p[i] for p in points)/len(points) for i in (0,1)],0
    c=[sum((a[i]+b[i])*v for a,b,v in zip(points,points[1:]+points[:1],cross))/(3*twice) for i in (0,1)]
    return c,abs(twice)/2


def proj_batch(points, inverse=False):
    utm_args=['+proj=utm','+zone=49','+datum=WGS84','+units=m']
    geo_args=['+proj=longlat','+datum=WGS84']
    command=['cs2cs',*(utm_args if inverse else geo_args),'+to',*(geo_args if inverse else utm_args),'-f','%.10f']
    run=subprocess.run(command,input=''.join(f'{p[0]:.12f} {p[1]:.12f}\n' for p in points),capture_output=True,text=True,check=True)
    result=[list(map(float,line.split()[:2])) for line in run.stdout.splitlines()]
    if len(result)!=len(points) or any(not math.isfinite(v) for p in result for v in p):raise ValueError('PROJ conversion failed')
    return result


def main():
    ap=argparse.ArgumentParser();ap.add_argument('study',type=Path);ap.add_argument('--project',type=Path,default=Path('/root/scut_sumo'))
    args=ap.parse_args();study=args.study.resolve();project=args.project
    source=ET.parse(study/'osm-latest-campus-bbox-20261116.osm').getroot()
    nodes={n.get('id'):(float(n.get('lon')),float(n.get('lat'))) for n in source.findall('node')}
    ways={w.get('id'):w for w in source.findall('way')}
    rings=json.loads((study/'campus-boundary-rings.json').read_text())
    overrides=json.loads((study/'campus_feature_overrides.json').read_text())['features']
    network=ET.parse(study/'scut_campus_ped.net.xml').getroot()
    location=network.find('location');offset=tuple(map(float,location.get('netOffset').split(',')))
    assert '+zone=49' in location.get('projParameter')
    def xy(p):
        x,y=utm(*p,49);return [x+offset[0],y+offset[1]]
    def polygons(el):
        if el.tag=='node':return []
        if el.tag=='way':return [('outer',[xy(nodes[nd.get('ref')]) for nd in el.findall('nd')])]
        result=[]
        for role in ['outer','inner']:
            parts=[]
            for m in el.findall('member'):
                if m.get('type')=='way' and m.get('role')==role:
                    if m.get('ref') not in ways:raise ValueError('Missing member '+m.get('ref'))
                    parts.append([nd.get('ref') for nd in ways[m.get('ref')].findall('nd')])
            result.extend((role,[xy(nodes[n]) for n in ring]) for ring in join_rings(parts))
        return result
    def feature(el,category,name):
        poly=polygons(el)
        if el.tag=='node':reference=xy(nodes[el.get('id')]);area=0
        else:
            masses=[]
            for role,pts in poly:
                c,a=center_area(pts);masses.append((c,a if role=='outer' else -a))
            area=sum(a for c,a in masses)
            if area<=0:raise ValueError('Nonpositive feature area '+el.get('id'))
            reference=[sum(c[i]*a for c,a in masses)/area for i in (0,1)]
        return {'source_id':el.tag+'/'+el.get('id'),'label':name,'category':category,'xy':reference,
                'area_m2':round(area,2),'polygons':[{'role':role,'xy':pts} for role,pts in poly],
                'tags':tags(el),'geometry_status':'osm_not_surveyed','horizontal_accuracy_m':None}

    raw=[]
    # Retain all building features, including multipolygon relations.
    for el in source:
        t=tags(el)
        if 'building' not in t:continue
        key=el.tag+'/'+el.get('id');name=overrides.get(key,{}).get('label') or t.get('name') or t.get('name:zh') or ''
        f=feature(el,'building',name)
        # Compare projected reference to known lon/lat later; source point
        # membership is sufficient for these wholly campus-local buildings.
        test=[]
        if el.tag=='way':test=[nodes[nd.get('ref')] for nd in el.findall('nd')]
        else:
            for member in el.findall('member'):
                if member.get('type')=='way' and member.get('ref') in ways:test += [nodes[nd.get('ref')] for nd in ways[member.get('ref')].findall('nd')]
        c=[sum(v[i] for v in test)/len(test) for i in (0,1)]
        if not any(contains(c,ring) for ring in rings):continue
        if key=='way/308238889':continue  # Hotel explicitly excluded by user.
        canonical=re.match(r'^(C\d+|D\d+)',name)
        if canonical:name=canonical[1]
        elif re.match(r'^B\d+',name) and '后座' not in name:name=re.match(r'^B\d+',name)[0]
        for prefix,label in [('T8','第一饭堂'),('T11','第二饭堂'),('T3','图书馆'),('T12','校医院'),('T1礼堂','学术大讲堂')]:
            if name.startswith(prefix):name=label;break
        f['label']=name or '未命名建筑 '+el.get('id')
        if key in overrides:f['name_source']='user_confirmed_2026-11-16'
        raw.append(f)
    # Group athletic track + infield as one destination, avoiding double-count.
    sports=[('relation','4097377','生活区田径场'),('relation','4097366','教学区田径场'),
            ('way','307102525','教学区篮球场'),('way','308238846','生活区篮球场'),
            ('way','459139012','生活区北侧篮球场'),('way','308238851','网球场'),
            ('way','308238838','体育馆'),('way','266786065','室外游泳池'),
            ('node','4015482164','音乐厅')]
    for kind,id,name in sports:
        el=source.find(f"./{kind}[@id='{id}']")
        if el is None:raise ValueError('Missing required facility '+name)
        raw.append(feature(el,'sports' if name!='音乐厅' else 'facility',name))

    edges={e.get('id'):e for e in network.findall('edge')}
    junctions={j.get('id'):j for j in network.findall('junction') if j.get('type')!='internal'}
    lanes=[];roads=[];neighbours=defaultdict(set)
    for eid,e in edges.items():
        if e.get('function') is not None:continue
        ped=[]
        for lane in e.findall('lane'):
            allow=lane.get('allow');deny=lane.get('disallow','').split()
            if (allow is None or 'pedestrian' in allow.split()) and 'pedestrian' not in deny:
                shape=[list(map(float,v.split(','))) for v in lane.get('shape').split()]
                ped.append((eid,lane.get('id'),float(lane.get('length')),shape))
        if not ped:continue
        lanes.extend(ped)
        a,b=e.get('from'),e.get('to');neighbours[a].add(b);neighbours[b].add(a)
        roads.append({'id':eid,'from':a,'to':b,'shape':ped[0][3]})
    def access(point):
        nearest=None
        for eid,lid,length,shape in lanes:
            dist,pos,q=project_on_shape(point,shape)
            geom=sum(math.dist(a,b) for a,b in zip(shape,shape[1:]))
            value=(dist,eid,lid,max(.2,min(length-.2,pos*length/geom)),q)
            if nearest is None or value[0]<nearest[0]:nearest=value
        return {'edge_id':nearest[1],'lane_id':nearest[2],'pos':nearest[3],'xy':nearest[4],
                'offset_m':round(nearest[0],3),'status':'nearest_walkable_lane_not_surveyed_entrance'}
    access_source=study/'building_access.json' if (study/'building_access.json').exists() else project/'building_access.json'
    legacy_source=study/'legacy_collection_points.csv' if (study/'legacy_collection_points.csv').exists() else project/'collection_points.csv'
    e_access=json.loads(access_source.read_text())
    old=list(csv.DictReader(legacy_source.open()))
    old_by_name={p['label']:p['id'] for p in old if p['type']=='building'}
    reserved={p['id'] for p in old};next_b=max(int(v[1:]) for v in reserved if v.startswith('B'))+1
    seen_names=set();all_points=[]
    # Larger building part receives legacy canonical ID for shared A4 label.
    raw.sort(key=lambda f:(f['label'],-f['area_m2'],f['source_id']))
    for f in raw:
        label=f['label']
        if label in old_by_name and label not in seen_names:f['id']=old_by_name[label]
        else:f['id']=f'B{next_b:03d}';next_b+=1
        if label in seen_names:f['label']=label+'（独立楼体 '+f['source_id'].split('/')[1]+'）'
        seen_names.add(label)
        f['access']=access(f['xy'])
        if label in e_access:
            m=e_access[label];eid=m['edge_id'];lane=edges[eid].find('lane');shape=[list(map(float,v.split(','))) for v in lane.get('shape').split()]
            f['access']={'edge_id':eid,'lane_id':lane.get('id'),'pos':float(lane.get('length'))-.5,
                         'xy':shape[-1],'offset_m':round(math.dist(f['xy'],shape[-1]),3),'status':'user_topology_geometry_estimated'}
        f['sampling_method']='actual_trip_arrival_departure_events'
        all_points.append(f)
    # Preserve all old intersection IDs and add any previously excluded junction.
    old_i={p['node_id']:p['id'] for p in old if p['type']=='intersection'}
    next_i=max([int(v[1:]) for v in reserved if v.startswith('I')]+[0])+1
    for nid in sorted(neighbours):
        if len(neighbours[nid])<3:continue
        j=junctions[nid]
        pid=old_i.get(nid)
        if not pid:pid=f'I{next_i:03d}';next_i+=1
        all_points.append({'id':pid,'source_id':'sumo-junction/'+nid,'label':'路口 '+nid,'category':'intersection',
                           'xy':[float(j.get('x')),float(j.get('y'))],'node_id':nid,'degree':len(neighbours[nid]),
                           'geometry_status':'network_geometry_not_surveyed','horizontal_accuracy_m':None,
                           'sampling_method':'junction_traversal_1s_fcd','polygons':[]})
    # North gate inner approach only: the real gate location remains unsurveyed.
    j=junctions['2540493307']
    gate={'id':'G001','source_id':'sumo-junction/2540493307','label':'北门内侧接入点','category':'gate',
          'xy':[float(j.get('x')),float(j.get('y'))],'geometry_status':'gate_proxy_not_surveyed',
          'horizontal_accuracy_m':None,'polygons':[],
          'access':{'edge_id':'e_north_lower_path','pos':.5,'xy':[float(j.get('x')),float(j.get('y'))],
                    'offset_m':0,'status':'gate_inner_approach_proxy'},'sampling_method':'actual_trip_arrival_departure_events'}
    manual=json.loads((study/'manual_sites.json').read_text())
    for site in manual['sites']:
        if 'network_node' in site:
            j=junctions[site['network_node']];point=[float(j.get('x')),float(j.get('y'))]
            source_id='sumo-junction/'+site['network_node'];status='gate_proxy_not_surveyed'
        elif 'osm_node' in site:
            point=xy(nodes[site['osm_node']]);source_id='node/'+site['osm_node'];status='osm_gate_not_surveyed'
        else:
            point=xy([site['lon'],site['lat']]);source_id=site['source_id'];status=site['geometry_status']
        all_points.append({'id':site['id'],'source_id':source_id,'label':site['label'],
                           'category':'gate' if site['id'].startswith('G') else 'shop','xy':point,
                           'geometry_status':status,'horizontal_accuracy_m':None,'polygons':[],
                           'access':access(point),'pickup_allowed':site.get('pickup_allowed',False),
                           'sampling_method':'actual_trip_arrival_departure_events'})
    coords=proj_batch([(p['xy'][0]-offset[0],p['xy'][1]-offset[1]) for p in all_points],inverse=True)
    access_points=[p for p in all_points if 'access' in p]
    geo_access=proj_batch([(p['access']['xy'][0]-offset[0],p['access']['xy'][1]-offset[1]) for p in access_points],inverse=True)
    for p,(lon,lat) in zip(all_points,coords):p['lon']=f'{lon:.8f}';p['lat']=f'{lat:.8f}'
    for p,(lon,lat) in zip(access_points,geo_access):p['access'].update(lon=f'{lon:.8f}',lat=f'{lat:.8f}')
    returned=proj_batch([(float(p['lon']),float(p['lat'])) for p in all_points])
    max_roundtrip=max(math.dist([x+offset[0],y+offset[1]],p['xy']) for p,(x,y) in zip(all_points,returned))
    assert max_roundtrip<.01,max_roundtrip
    assert len({p['id'] for p in all_points})==len(all_points)
    by_label={p['label']:p for p in all_points}
    for name in ['B13','校医院','生活区田径场','教学区田径场','教学区篮球场','生活区篮球场']:
        assert name in by_label,name
    assert by_label['校医院']['xy'][1]>by_label['第二饭堂']['xy'][1]
    assert by_label['第一饭堂']['xy'][1]<by_label['生活区田径场']['xy'][1]<by_label['第二饭堂']['xy'][1]
    assert by_label['教学区田径场']['xy'][1]<by_label['图书馆']['xy'][1]
    output=study/'output';output.mkdir(exist_ok=True)
    registry={'coordinate_system':'EPSG:4326','network_projection':location.attrib,'points':all_points,'roads':roads,
              'coordinate_roundtrip_max_m':max_roundtrip,'physical_accuracy_m':None,
              'point_count':len(all_points),'source_sha256':hashlib.sha256((study/'osm-latest-campus-bbox-20261116.osm').read_bytes()).hexdigest()}
    (output/'campus_registry.json').write_text(json.dumps(registry,ensure_ascii=False,separators=(',',':'))+'\n')
    fields=['id','label','category','source_id','lat','lon','x_m','y_m','node_id','access_lat','access_lon','access_edge','access_pos_m',
            'access_offset_m','sampling_method','geometry_status','horizontal_accuracy_m','coordinate_system']
    with (output/'collection_points_detailed.csv').open('w',newline='',encoding='utf-8-sig') as file:
        writer=csv.DictWriter(file,fieldnames=fields);writer.writeheader()
        for p in all_points:
            a=p.get('access',{})
            writer.writerow(dict(id=p['id'],label=p['label'],category=p['category'],source_id=p['source_id'],lat=p['lat'],lon=p['lon'],
                                 x_m=f"{p['xy'][0]:.4f}",y_m=f"{p['xy'][1]:.4f}",node_id=p.get('node_id',''),access_lat=a.get('lat',''),access_lon=a.get('lon',''),
                                 access_edge=a.get('edge_id',''),access_pos_m=a.get('pos',''),access_offset_m=a.get('offset_m',''),
                                 sampling_method=p['sampling_method'],geometry_status=p['geometry_status'],horizontal_accuracy_m='',coordinate_system='EPSG:4326'))
    print(json.dumps({'points':len(all_points),'buildings':sum(p['category']=='building' for p in all_points),
                      'intersections':sum(p['category']=='intersection' for p in all_points),'coordinate_roundtrip_max_m':max_roundtrip},ensure_ascii=False))


if __name__=='__main__':main()
