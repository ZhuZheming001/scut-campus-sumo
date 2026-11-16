#!/usr/bin/env python3
"""Probe real SUMO walk–bicycle–walk stages without changing lane permissions."""
import json,math,os,sys
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
from geometry import project_on_shape,write_xml

def main():
    p=Path(sys.argv[1]).resolve();out=p/'output/cycling_probe';out.mkdir(exist_ok=True)
    net=ET.parse(p/'scut_campus_ped.net.xml').getroot()
    candidates=[]
    for edge in net.findall('edge'):
        if edge.get('function') is not None:continue
        bike=[];ped=[]
        for lane in edge.findall('lane'):
            allow=lane.get('allow','').split();deny=lane.get('disallow','').split()
            if ('bicycle' in allow or not allow) and 'bicycle' not in deny:bike.append(lane)
            if ('pedestrian' in allow or not allow) and 'pedestrian' not in deny:ped.append(lane)
        if bike and ped:
            lane=ped[0];shape=[tuple(map(float,x.split(','))) for x in lane.get('shape').split()]
            candidates.append((edge.get('id'),float(lane.get('length')),shape))
    points=json.loads((p/'output/campus_registry.json').read_text())['points'];names={v['label']:v for v in points if 'access' in v}
    def parking(point):
        values=[]
        for eid,length,shape in candidates:
            d,pos,q=project_on_shape(point['xy'],shape);geom=sum(math.dist(a,b) for a,b in zip(shape,shape[1:]))
            values.append((d,eid,max(2,min(length-2,pos*length/geom))))
        return sorted(values)[0]
    routes=ET.Element('routes');ET.SubElement(routes,'vType',id='probe_bike',vClass='bicycle',maxSpeed='4.2',length='1.8',width='.65',accel='1.2',decel='3')
    types=ET.Element('routes');ET.SubElement(types,'vType',id='probe_bike',vClass='bicycle',maxSpeed='4.2');write_xml(out/'types.rou.xml',types)
    sys.path.append('/usr/share/sumo/tools');import traci
    traci.start(['sumo','-n',str(p/'scut_campus_ped.net.xml'),'-r',str(out/'types.rou.xml'),'--no-step-log','true'])
    cases=[]
    try:
        for index,(a,b) in enumerate([('C1','第一饭堂'),('C10','第二饭堂'),('E2','A1')]):
            origin,dest=names[a],names[b];aa,bb=parking(origin),parking(dest)
            bike=traci.simulation.findRoute(aa[1],bb[1],vType='probe_bike')
            if not bike.edges:cases.append({'from':a,'to':b,'bike_route':False});continue
            first=traci.simulation.findIntermodalRoute(origin['access']['edge_id'],aa[1],departPos=origin['access']['pos'],arrivalPos=aa[2])
            last=traci.simulation.findIntermodalRoute(bb[1],dest['access']['edge_id'],departPos=bb[2],arrivalPos=dest['access']['pos'])
            if not first or not last:continue
            vid='bike'+str(index);vehicle=ET.SubElement(routes,'vehicle',id=vid,type='probe_bike',depart='triggered',departPos=str(aa[2]),arrivalPos=str(bb[2]))
            ET.SubElement(vehicle,'route',edges=' '.join(bike.edges))
            person=ET.SubElement(routes,'person',id='rider'+str(index),depart=str(index*20),departPos=str(origin['access']['pos']))
            ET.SubElement(person,'walk',edges=' '.join(first[0].edges),arrivalPos=str(aa[2]))
            ET.SubElement(person,'ride',attrib={'from':aa[1],'to':bb[1],'lines':vid,'arrivalPos':str(bb[2])})
            ET.SubElement(person,'walk',edges=' '.join(last[0].edges),arrivalPos=str(dest['access']['pos']))
            cases.append({'from':a,'to':b,'bike_route':True,'origin_access':aa,'dest_access':bb,'ride_edges':list(bike.edges)})
    finally:traci.close()
    write_xml(out/'probe.rou.xml',routes)
    result=subprocess.run(['sumo','-n',str(p/'scut_campus_ped.net.xml'),'-r',str(out/'probe.rou.xml'),'--end','7200','--no-step-log','true',
                           '--tripinfo-output',str(out/'tripinfo.xml'),'--tripinfo-output.write-unfinished','true','--fcd-output',str(out/'fcd.xml')],capture_output=True,text=True,timeout=45)
    (out/'sumo.log').write_text(result.stdout+result.stderr)
    (out/'probe_cases.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2)+'\n')
    print('exit',result.returncode,result.stderr[-2000:]);print(json.dumps(cases,ensure_ascii=False))
    if result.returncode:raise SystemExit(result.returncode)
    data=ET.parse(out/'tripinfo.xml').getroot()
    for person in data.findall('personinfo'):print(person.get('id'),[(s.tag,s.attrib) for s in person])

if __name__=='__main__':main()
