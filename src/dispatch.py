"""Event-driven actual-arrival dispatch: one active trip per fixed identity."""
from collections import defaultdict
import heapq,json,math,os,sys,time
from pathlib import Path
import xml.etree.ElementTree as ET
from dining import dining_dwell
from geometry import write_xml

def run_dispatch(study, folder, command, plan):
    os.environ.setdefault('SUMO_HOME','/usr/share/sumo');sys.path.append(os.environ['SUMO_HOME']+'/tools');import traci
    all_routes=ET.parse(study/'output/demand.rou.xml').getroot()
    people={p.get('id'):p for p in all_routes.findall('person')}
    static=ET.Element('routes')
    for e in all_routes:
        if e.tag!='person':static.append(e)
    routefile=folder/'runtime_vehicles.rou.xml';write_xml(routefile,static)
    command.extend(['--route-files',str(routefile),'--end',str(plan['assumptions']['days']*86400+1)])
    by_agent=defaultdict(list)
    for p in plan['plans']:by_agent[p['agent']].append(p)
    for ps in by_agent.values():ps.sort(key=lambda p:(p['depart'],p['id']))
    pending=[];active={};next_index={};completed=0;delayed=0;max_delay=0;last_progress=-1
    for aid,ps in by_agent.items():
        next_index[aid]=0;heapq.heappush(pending,(ps[0]['depart'],aid))
    end=plan['assumptions']['days']*86400
    with (folder/'sumo.log').open('w') as log:
        traci.start(command,stdout=log)
        try:
            now=0
            while now<end and (pending or active):
                while pending and pending[0][0]<=now:
                    due,aid=heapq.heappop(pending);p=by_agent[aid][next_index[aid]];el=people[p['id']]
                    first=el.find('walk');origin=first.get('edges').split()[0]
                    traci.person.add(p['id'],origin,float(el.get('departPos')),typeID=el.get('type'))
                    for stage in el:
                        if stage.tag=='walk':traci.person.appendWalkingStage(p['id'],stage.get('edges').split(),float(stage.get('arrivalPos')))
                        elif stage.tag=='stop':traci.person.appendWaitingStage(p['id'],float(stage.get('duration')),'delivery_pickup')
                        elif stage.tag=='ride':
                            traci.person.appendDrivingStage(p['id'],stage.get('to'),stage.get('lines'))
                            idx=traci.person.getRemainingStages(p['id'])-1
                            st=traci.person.getStage(p['id'],idx);st.arrivalPos=float(stage.get('arrivalPos'));traci.person.replaceStage(p['id'],idx,st)
                    active[p['id']]=p
                    delay=now-p['depart']
                    if delay>5:delayed+=1;max_delay=max(max_delay,delay)
                target=min(end,now+5)
                if not active and pending:target=min(end,max(target,pending[0][0]))
                traci.simulationStep(float(target));now=traci.simulation.getTime()
                present=set(traci.person.getIDList())
                finished=set(active)-present
                for tid in finished:
                    p=active.pop(tid);aid=p['agent'];completed+=1
                    dwell=p.get('dwell_after',0)
                    if p.get('meal_service'):
                        service=p['meal_service'];dwell=dining_dwell(now,service['meal'],service['eating_seconds'],service['queue_key'])
                    ready=max(now+dwell,p.get('stay_until') or 0)
                    next_index[aid]+=1;ps=by_agent[aid]
                    if next_index[aid]<len(ps):
                        nxt=ps[next_index[aid]]
                        depart=ready if nxt.get('follow_previous') else max(ready,nxt['depart'])
                        heapq.heappush(pending,(math.ceil(depart),aid))
                if int(now//900)!=last_progress:
                    last_progress=int(now//900)
                    status={'simulation_seconds':now,'simulation_days':now/86400,'active_people':len(active),'completed_trips':completed,'total_trips':len(plan['plans']),'delayed_departures':delayed,'max_departure_delay_s':max_delay}
                    (folder/'progress.json.tmp').write_text(json.dumps(status)+'\n');os.replace(folder/'progress.json.tmp',folder/'progress.json')
            if active or pending:raise RuntimeError(f'Unfinished at day end: {len(active)} active, {len(pending)} pending')
        finally:traci.close()
    (folder/'dispatch_report.json').write_text(json.dumps({'completed_trips':completed,'delayed_departures':delayed,'max_departure_delay_s':max_delay,'one_active_trip_per_agent':True},indent=2)+'\n')
