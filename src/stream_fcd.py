#!/usr/bin/env python3
"""Read every native 1s FCD frame; retain exact point passages and sampled paths.
Full-population point events are preserved; only 300 people's replay coordinates
are retained. The large, redundant full-population XML is never stored on disk.
"""
import csv,gzip,json,random,sys
from pathlib import Path
import xml.etree.ElementTree as ET

def main():
    study,folder=map(Path,sys.argv[1:3]);registry=json.loads((study/'output/campus_registry.json').read_text())
    cfg=json.loads((study/'study_config.json').read_text());ids=[f'agent{i:03d}' for i in range(cfg['sample_population'])]
    sampled=set(random.Random(991).sample(sorted(ids),min(300,len(ids))))
    net=ET.parse(study/'scut_campus_ped.net.xml').getroot();edges={e.get('id'):e for e in net.findall('edge')}
    nodes={p['node_id']:p['id'] for p in registry['points'] if p['category']=='intersection'}
    internal={};order=sorted(nodes,key=len,reverse=True)
    for eid,e in edges.items():
        if e.get('function') is not None:
            for nid in order:
                if eid.startswith(':'+nid+'_'):internal[eid]=nid;break
    positions=0;timesteps=0;passes=0;states={};sample_state={}
    with (folder/'trajectories.pipe').open('rb') as source,gzip.open(folder/'trajectories.xml.gz','wb',compresslevel=3) as target,gzip.open(folder/'junction_events.csv.gz','wt',newline='',encoding='utf-8') as events:
        target.write(b'<fcd-export>\n');writer=csv.writer(events);writer.writerow(['time_s','point_id','agent','trip'])
        iterator=ET.iterparse(source,events=('start','end'));_,root=next(iterator)
        for event,el in iterator:
            if event!='end' or el.tag!='timestep':continue
            t=float(el.get('time'));timesteps+=1;frame=ET.Element('timestep',time=el.get('time'));seen=set()
            for person in el.iter('person'):
                positions+=1;tid=person.get('id');aid=tid.split('_t')[0];eid=person.get('edge');seen.add(tid)
                previous=states.get(tid,{})
                node=internal.get(eid);before=previous.get('normal_edge')
                if node is None and eid in edges and edges[eid].get('function') is None:
                    if before and before!=eid:
                        a,b=edges[before],edges[eid];common={a.get('from'),a.get('to')}&{b.get('from'),b.get('to')}
                        node=next((v for v in common if v in nodes),None)
                    previous['normal_edge']=eid
                if node and node!=previous.get('last_counted_node'):
                    writer.writerow([t,nodes[node],aid,tid]);passes+=1;previous['last_counted_node']=node
                if eid in edges and edges[eid].get('function') is None and previous.get('last_counted_node') not in [edges[eid].get('from'),edges[eid].get('to')]:previous['last_counted_node']=None
                states[tid]=previous
                if aid in sampled:
                    last=sample_state.get(tid)
                    if last is None or t-last[0]>=10 or eid!=last[1]:
                        frame.append(ET.Element('person',dict(person.attrib)));sample_state[tid]=(t,eid)
            if len(frame):target.write(ET.tostring(frame)+b'\n')
            states={k:v for k,v in states.items() if k in seen}
            el.clear();root.clear()
        target.write(b'</fcd-export>\n')
    (folder/'fcd_stream_report.json').write_text(json.dumps({'full_population_fcd_positions_processed':positions,'full_population_fcd_timesteps':timesteps,'junction_pass_events':passes,'native_event_sample_seconds':1,'replay_agent_sample':len(sampled),'retained_trajectory_interval_seconds':10,'full_population_xml_retained':False},indent=2)+'\n')

if __name__=='__main__':main()
