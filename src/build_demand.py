#!/usr/bin/env python3
"""Build a reproducible 100-agent, seven-day scenario with sourced rules."""
import argparse
from collections import Counter
import csv
import heapq
import json
import math
import os
from pathlib import Path
import random
import sys
import xml.etree.ElementTree as ET
from geometry import write_xml, project_on_shape
from collect_points import proj_batch
from cycling import Cycling
from route_choices import RouteChoices
from datetime import date, timedelta


def sec(text):
    h,m=map(int,text.split(':'));return h*3600+m*60


def apportion(weights,total):
    s=sum(weights.values());result={k:math.floor(v/s*total) for k,v in weights.items()}
    order=sorted(weights,key=lambda k:weights[k]/s*total-result[k],reverse=True)
    for k in order[:total-sum(result.values())]:result[k]+=1
    return result


def main():
    ap=argparse.ArgumentParser();ap.add_argument('study',type=Path);args=ap.parse_args()
    study=args.study.resolve();out=study/'output';cfg=json.loads((study/'study_config.json').read_text())
    assert (cfg['sample_population']==100 and cfg['days']==7) or (cfg['sample_population']==18700 and 1<=cfg['days']<=7), 'Only approved test sizes and bounded weekly production chunks'
    population=cfg['sample_population'];days=cfg['days'];start_weekday=date.fromisoformat(cfg['start_date']).weekday()
    registry=json.loads((out/'campus_registry.json').read_text());points=registry['points']
    pmap={p['id']:p for p in points};names={p['label']:p for p in points if 'access' in p}
    def pid(name):return names[name]['id']
    profile_seed=cfg.get('profile_seed',cfg['seed']);profile_rng=random.Random(profile_seed)
    rng=random.Random(cfg['seed']);counts=apportion(cfg['population'],population)
    roster=[]
    for group,n in counts.items():
        for k in range(n):
            if group=='C_student':home=pid(f'C{k%17+1}')
            elif group=='E_student':home=pid(f'E{k%3+1}')
            elif group=='D_staff':home=pid(f'D{k%5+1}')
            else:home=pid(['教学区东门','教学区南门','教学区西门'][k%3])
            role='student' if 'student' in group else 'lecturer' if group=='D_staff' else 'administrative'
            roster.append({'id':f'agent{len(roster):03d}','group':group,'role':role,'home':home,'number':len(roster),'speed':1.1+(len(roster)%5)*.1,'preferred_bridge':profile_rng.choice(['307102512','354158222'])})
    students=[a for a in roster if a['role']=='student']
    riders=list(roster);random.Random(profile_seed+919).shuffle(riders)
    for i,a in enumerate(riders):
        a['bicycle_access']='private' if i<round(population*.15) else 'shared' if i<round(population*.25) else 'none'
        a['bike_location']=cfg.get('initial_bike_locations',{}).get(a['id'],a['home']) if i<round(population*.15) else None
    shuffled=list(students);random.Random(profile_seed+cfg.get('week_index',0)*101).shuffle(shuffled)
    for i,a in enumerate(shuffled):a['evening_days']=sorted([i%7,(i+3)%7])
    day_cohorts={}
    late_sets={};early_sets={}
    for day in range(days):
        weekday_index=(start_weekday+day)%7
        order=list(students);random.Random(cfg['seed']+day*37).shuffle(order)
        amounts=apportion(cfg['class_cohorts'],len(order));idx=0;day_cohorts[day]={}
        for typ,n in amounts.items():
            for a in order[idx:idx+n]:day_cohorts[day][a['id']]=typ
            idx+=n
        for block in range(5):
            eligible=[a for a in students if (weekday_index in a['evening_days'] if block==4 else weekday_index<5 and (block<2 if weekday_index==3 else block!=(a['number']+weekday_index)%4))]
            choose=random.Random(cfg['seed']+day*101+block*7)
            late_sets[(day,block)]={a['id'] for a in choose.sample(eligible,math.floor(len(eligible)*cfg['late_allowance']['share']))}
            if block==1:early_sets[day]={a['id'] for a in choose.sample(eligible,math.floor(len(eligible)*cfg['noon_early_exit']['share']))}

    os.environ.setdefault('SUMO_HOME','/usr/share/sumo');sys.path.append(os.environ['SUMO_HOME']+'/tools')
    import traci
    planner_log=open(out/'route_planner.log','w')
    planner_types=ET.Element('routes');ET.SubElement(planner_types,'vType',id='study_bicycle',vClass='bicycle',maxSpeed='4.2')
    write_xml(out/'planner_types.rou.xml',planner_types)
    traci.start(['sumo','-n',str(study/'scut_campus_ped.net.xml'),'-r',str(out/'planner_types.rou.xml'),'--no-step-log','true','--no-warnings','true','--end','1'],stdout=planner_log)
    route_cache={}
    def route(a,b):
        if a==b:return {'length':0,'edges':[]}
        key=(a,b)
        if key not in route_cache:
            x,y=pmap[a]['access'],pmap[b]['access']
            stages=traci.simulation.findIntermodalRoute(x['edge_id'],y['edge_id'],departPos=x['pos'],arrivalPos=y['pos'],speed=1.1)
            if not stages or any(s.type!=2 for s in stages):raise RuntimeError('No walking route: '+pmap[a]['label']+' -> '+pmap[b]['label'])
            route_cache[key]={'length':sum(s.length for s in stages),'edges':[e for s in stages for e in s.edges]}
        return route_cache[key]
    reference=pid('A1')
    try:
        network=ET.parse(study/'scut_campus_ped.net.xml').getroot()
        candidates=[]
        for edge in network.findall('edge'):
            if edge.get('function') is not None:continue
            for lane in edge.findall('lane'):
                allow=lane.get('allow');deny=lane.get('disallow','').split()
                if (allow is None or 'pedestrian' in allow.split()) and 'pedestrian' not in deny:
                    shape=[list(map(float,v.split(','))) for v in lane.get('shape').split()]
                    candidates.append((edge.get('id'),lane.get('id'),float(lane.get('length')),shape))
        adjusted=[]
        for p in points:
            if 'access' not in p:continue
            try:
                route(p['id'],reference);route(reference,p['id'])
            except RuntimeError:
                previous=dict(p['access']);ordered=[]
                for eid,lid,length,shape in candidates:
                    dist,pos,q=project_on_shape(p['xy'],shape)
                    geom=sum(math.dist(a,b) for a,b in zip(shape,shape[1:]))
                    ordered.append((dist,eid,lid,max(.2,min(length-.2,pos*length/geom)),q))
                rejected=[previous['edge_id']]
                for dist,eid,lid,pos,q in sorted(ordered)[:40]:
                    if eid in rejected:continue
                    p['access']={'edge_id':eid,'lane_id':lid,'pos':pos,'xy':q,'offset_m':round(dist,3),
                                 'status':'nearest_bidirectionally_reachable_lane_not_surveyed_entrance'}
                    route_cache.pop((p['id'],reference),None);route_cache.pop((reference,p['id']),None)
                    try:
                        route(p['id'],reference);route(reference,p['id']);break
                    except RuntimeError:rejected.append(eid)
                else:raise RuntimeError('No reachable access within 40 nearest candidates: '+p['label'])
                p['access']['rejected_disconnected_edges']=rejected
                adjusted.append({'id':p['id'],'label':p['label'],'old_edge':previous['edge_id'],
                                 'new_edge':p['access']['edge_id'],'offset_m':p['access']['offset_m']})
            p['access']['route_preflight']='bidirectional_to_A1'
        if adjusted:
            off=tuple(map(float,registry['network_projection']['netOffset'].split(',')))
            facilities=[p for p in points if 'access' in p]
            geo=proj_batch([(p['access']['xy'][0]-off[0],p['access']['xy'][1]-off[1]) for p in facilities],inverse=True)
            for p,(lon,lat) in zip(facilities,geo):p['access'].update(lon=f'{lon:.8f}',lat=f'{lat:.8f}')
            registry['access_adjustments']=adjusted
            (out/'campus_registry.json').write_text(json.dumps(registry,ensure_ascii=False,separators=(',',':'))+'\n')
            with (out/'collection_points_detailed.csv').open(encoding='utf-8-sig',newline='') as file:
                reader=csv.DictReader(file);fields=reader.fieldnames;rows=list(reader)
            for row in rows:
                a=pmap[row['id']].get('access',{})
                if a:row.update(access_lat=a['lat'],access_lon=a['lon'],access_edge=a['edge_id'],access_pos_m=a['pos'],access_offset_m=a['offset_m'])
            with (out/'collection_points_detailed.csv').open('w',encoding='utf-8-sig',newline='') as file:
                writer=csv.DictWriter(file,fieldnames=fields);writer.writeheader();writer.writerows(rows)
        print(json.dumps({'access_adjustments':adjusted},ensure_ascii=False),flush=True)
        cycling=Cycling(network,points,traci,rng)
        route_choices=RouteChoices(network,points,json.loads((study/'campus-boundary-rings.json').read_text()),traci,route,rng,population)
        morning_ids={a['id'] for a in rng.sample(students,max(1,round(population*.003)))}
        def duration(a,b,agent):return math.ceil(route(a,b)['length']/(agent['speed']*.82)+90)
        def weighted(options,origin):
            weights=[]
            for target,attraction in options:
                distance=route(origin,target)['length']
                weights.append(attraction*math.exp(-distance/1500))
            return rng.choices([p for p,w in options],weights=weights,k=1)[0]
        def free_place(home,origin):
            return weighted([(pid('图书馆'),1.0),(pid('生活区田径场'),.3),(pid('教学区田径场'),.3),
                             (pid('生活区篮球场'),.25),(pid('教学区篮球场'),.25),(home,.8)],origin)
        gates=[p['id'] for p in points if p.get('pickup_allowed')]
        plans=[];lessons=[];meal_choices=[]
        def build_agent(agent):
            current=agent['home'];release=0;trip_index=0;agent['initial_location']=current
            def visit(target,desired,kind,until=None,hard=False,allow_late=False,official_start=None,depart_now=False,dwell=0,outside=False,follow_previous=False):
                nonlocal current,release,trip_index
                if target!=current:
                    chosen=route_choices.choose(current,target,agent,desired,limit_length=max(0,(desired-release-90)*agent['speed']*.82) if hard else None)
                    cycle=None if kind.startswith('morning') else cycling.offer(agent,current,target,chosen['length'])
                    travel=math.ceil(cycle['estimated_seconds']*1.22+90) if cycle else math.ceil(chosen['length']/(agent['speed']*.82)+90)
                    if allow_late:
                        travel=math.ceil(cycle['estimated_seconds']+15) if cycle else math.ceil(chosen['length']/(agent['speed']*.90)+15)
                    depart=release if depart_now else max(release,desired-travel)
                    hard_deadline=official_start+(160 if allow_late else -10) if official_start is not None else desired
                    minimum_travel=cycle['estimated_seconds'] if cycle else chosen['length']/agent['speed']
                    if hard and depart+minimum_travel>hard_deadline:
                        (out/'infeasible_debug.json').write_text(json.dumps({'agent':agent,'plans':[p for p in plans if p['agent']==agent['id']][-16:]},ensure_ascii=False,indent=2))
                        raise RuntimeError(f"Infeasible class transfer {agent['id']} {pmap[current]['label']} -> {pmap[target]['label']} {depart+travel-desired}s release={release%86400} desired={desired%86400} travel={travel}")
                    plans.append({'id':agent['id']+f'_t{trip_index:03d}','agent':agent['id'],'group':agent['group'],
                                  'depart':int(depart),'origin':current,'destination':target,'kind':kind,
                                  'walks':[[current,target]],'pickup_wait':0,'planned_arrival':int(depart+travel),
                                  'deadline':int(official_start+(180 if allow_late else 0)) if official_start is not None else None,'cycling':cycle,'approved_late':allow_late,'chosen_routes':[chosen],
                                  'stay_until':until,'dwell_after':dwell,'destination_outside':outside,'follow_previous':follow_previous})
                    trip_index+=1;release=depart+travel+dwell;current=target
                if until is not None:release=max(release,until)
            def meal(day,which,home,early=False):
                nonlocal current,release,trip_index
                weekend=(start_weekday+day)%7>=5
                weights=cfg['weekend_meals'][which] if weekend else cfg['meals'][which]
                keys=[k for k in ['canteen','delivery','mcdonalds','offcampus'] if k in weights]
                choice=rng.choices(keys,[weights[k] for k in keys])[0]
                meal_choices.append({'agent':agent['id'],'day':day,'meal':which,'choice':choice})
                base=day*86400
                # Class leavers go directly; free students can arrive before the peak.
                start=max(release,base+sec('11:35' if which=='lunch' else '17:03')+rng.randint(0,22*60))
                if choice in ('canteen','mcdonalds'):
                    target=weighted([(pid('第一饭堂'),1),(pid('第二饭堂'),1)],current) if choice=='canteen' else pid('麦当劳')
                    eating=rng.randint(17*60,23*60);arrival=start+duration(current,target,agent)
                    from dining import dining_dwell
                    dwell=dining_dwell(arrival,which,eating,agent['number']) if choice=='canteen' else eating+rng.randint(0,300)
                    if target==current:
                        # Already at a meal venue: record its dwell on the preceding journey.
                        if plans and plans[-1]['agent']==agent['id']:plans[-1]['dwell_after']=max(plans[-1].get('dwell_after',0),dwell)
                        release=max(release,start)+dwell
                    else:
                        release=max(release,start)
                        visit(target,arrival,which+'_'+choice,depart_now=True,dwell=dwell)
                        plans[-1]['meal_service']={'meal':which,'eating_seconds':eating,'queue_key':agent['number']} if choice=='canteen' else None
                    if (which=='lunch' and (not weekday or weekday_index==3 or free_block==2)) or (which=='dinner' and weekday_index not in agent['evening_days']):
                        visit(home,release+duration(current,home,agent),which+'_return_home',depart_now=True,follow_previous=True)
                elif choice=='offcampus':
                    gate=weighted([(g,1) for g in gates],current)
                    release=max(release,start)
                    visit(gate,start+duration(current,gate,agent),which+'_offcampus',depart_now=True,dwell=rng.randint(35*60,45*60) if which=='dinner' and weekday_index in agent['evening_days'] else rng.randint(40*60,75*60),outside=True)
                    if which!='dinner' or weekday_index not in agent['evening_days']:
                        visit(home,release+duration(current,home,agent),which+'_return_campus',depart_now=True,follow_previous=True)
                else:
                    distances={g:route(current,g)['length']+route(g,home)['length'] for g in gates}
                    reasonable=[g for g in gates if distances[g]<=min(distances.values())*1.25+100]
                    gate=weighted([(g,math.exp(-route(g,home)['length']/500)) for g in reasonable],current)
                    wait=rng.randint(*cfg['delivery_wait_seconds'])
                    first_r=route_choices.choose(current,gate,agent,start,limit_length=route(current,gate)['length']*1.15);second_r=route_choices.choose(gate,home,agent,start+wait,limit_length=route(gate,home)['length']*1.15)
                    first=math.ceil(first_r['length']/(agent['speed']*.82)+90);second=math.ceil(second_r['length']/(agent['speed']*.82)+90)
                    plans.append({'id':agent['id']+f'_t{trip_index:03d}','agent':agent['id'],'group':agent['group'],
                                  'depart':int(start),'origin':current,'destination':home,'kind':which+'_delivery',
                                  'walks':[[current,gate],[gate,home]],'pickup_gate':gate,'pickup_wait':wait,
                                  'chosen_routes':[first_r,second_r],
                                  'planned_arrival':int(start+first+wait+second),'deadline':None,'dwell_after':0})
                    trip_index+=1;release=start+first+wait+second;current=home
            def free_window(start,end,kind):
                nonlocal release
                latest=end-30*60
                options=[(pid('图书馆'),1),(pid('生活区田径场'),.25),(pid('教学区田径场'),.25),
                         (pid('生活区篮球场'),.25),(pid('教学区篮球场'),.25),(agent['home'],1)]
                for attempt in range(2):
                    if attempt and rng.random()>.6:break
                    begin=max(start,release)+rng.randint(0,450)
                    dwell=rng.randint(5*60,15*60) if attempt else rng.randint(10*60,20*60)
                    feasible=[(t,w) for t,w in options if t!=current and begin+duration(current,t,agent)+dwell<=latest]
                    if not feasible:break
                    target=weighted(feasible,current)
                    visit(target,begin+duration(current,target,agent),kind+('_errand' if attempt else ''),dwell=dwell)
                release=max(release,latest-rng.randint(0,10*60))
            for day in range(days):
                base=day*86400;weekday_index=(start_weekday+day)%7;weekday=weekday_index<5
                # Keep all agents attached to the same identity and home over
                # seven days; separate SUMO trip IDs avoid placing indoor
                # agents on sidewalks throughout classes/overnight stays.
                release=max(release,base)
                if agent['role']=='student':
                    early_lunch=False
                    if agent['id'] in morning_ids and (weekday or rng.random()<.6):
                        field=min([pid('生活区田径场'),pid('教学区田径场')],key=lambda p:route(current,p)['length'])
                        exercise_time=duration(current,field,agent)+duration(field,agent['home'],agent)+300
                        release=max(release,base+max(sec('06:30'),min(sec('06:30')+rng.randint(0,20*60),sec('07:30')-exercise_time)))
                        visit(field,release+duration(current,field,agent),'morning_exercise',depart_now=True,dwell=5*60)
                        visit(agent['home'],release+duration(current,agent['home'],agent),'morning_return',depart_now=True)
                    breakfast=cfg['meals']['breakfast']
                    if rng.random()<(breakfast['eat_probability'] if weekday else cfg['weekend_meals']['breakfast_probability']):
                        eat_canteen=rng.random()<breakfast['canteen_share_when_eating']
                        meal_choices.append({'agent':agent['id'],'day':day,'meal':'breakfast','choice':'canteen' if eat_canteen else 'home_other'})
                        if eat_canteen:
                            visit(weighted([(pid('第一饭堂'),1),(pid('第二饭堂'),1)],current),base+sec('07:45' if weekday else '08:15')+rng.randint(-600,600),'breakfast',dwell=rng.randint(8*60,16*60))
                    else:meal_choices.append({'agent':agent['id'],'day':day,'meal':'breakfast','choice':'skip'})
                    cohort=day_cohorts[day][agent['id']]
                    venue=pid(rng.choice(cfg['A_class_buildings'] if cohort.startswith('A') else cfg['B_class_buildings']))
                    free_block=(agent['number']+weekday_index)%4
                    for block,(start,end) in enumerate([('08:50','10:25'),('10:40','12:15'),('14:00','15:35'),('15:45','17:20')]):
                        if block==2:meal(day,'lunch',agent['home'],early=early_lunch)
                        scheduled=weekday and (block!=free_block if weekday_index!=3 else block<2)
                        if scheduled:
                            if cohort=='A_change' and block>0:
                                choices=[pid(n) for n in cfg['A_class_buildings'] if pid(n)!=venue]
                                desired=base+sec(start)-60
                                feasible=[v for v in choices if max(release,desired-duration(current,v,agent))+duration(current,v,agent)<=desired]
                                if feasible:choices=feasible
                                venue=rng.choice(choices)
                            start_t=base+sec(start);end_t=base+sec(end)
                            approved_late=agent['id'] in late_sets[(day,block)]
                            approved_early=block==1 and agent['id'] in early_sets[day]
                            actual_end=end_t-120 if approved_early else end_t
                            target_time=start_t+rng.randint(*cfg['late_allowance']['target_seconds']) if approved_late else min(start_t-60,max(start_t-rng.randint(180,600),release+duration(current,venue,agent)))
                            visit(venue,target_time,'class',until=actual_end,hard=True,allow_late=approved_late,official_start=start_t)
                            if approved_early:early_lunch=True
                            lessons.append({'agent':agent['id'],'day':day,'block':block,'start':start_t,'end':end_t,
                                            'venue':venue,'cohort':cohort,'periods':[block*2+1,block*2+2],
                                            'approved_late':approved_late,'approved_early':approved_early,'required_end':actual_end})
                        else:
                            if not weekday and block==2 and rng.random()<.20:
                                gate=weighted([(g,1) for g in gates],current)
                                visit(gate,base+sec('14:10')+rng.randint(0,1200),'weekend_outing',dwell=rng.randint(60*60,100*60),outside=True)
                                visit(agent['home'],release+duration(current,agent['home'],agent),'weekend_return_campus',depart_now=True,follow_previous=True)
                            else:free_window(base+sec(start)+(rng.randint(0,40*60) if not weekday else 0),base+sec(end),'free_activity')
                    meal(day,'dinner',agent['home'])
                    if weekday_index in agent['evening_days']:
                        # Two small periods form one evening course by default.
                        target=pid(rng.choice(cfg['A_class_buildings'] if cohort.startswith('A') else cfg['B_class_buildings']))
                        approved_late=agent['id'] in late_sets[(day,4)]
                        target_time=base+sec('19:00')+rng.randint(*cfg['late_allowance']['target_seconds']) if approved_late else min(base+sec('18:59'),max(base+sec('19:00')-rng.randint(180,600),release+duration(current,target,agent)))
                        visit(target,target_time,'evening_class',until=base+sec('20:40'),hard=True,allow_late=approved_late,official_start=base+sec('19:00'))
                        lessons.append({'agent':agent['id'],'day':day,'block':4,'start':base+sec('19:00'),
                                        'end':base+sec('20:40'),'venue':target,'cohort':cohort,'periods':[9,10],
                                        'approved_late':approved_late,'approved_early':False,'required_end':base+sec('20:40')})
                    else:
                        free_window(base+sec('19:05'),base+sec('21:10')+rng.randint(-30*60,45*60),'evening_free')
                    if rng.random()<.35:
                        free_window(max(release,base+sec('20:45')),base+sec('22:15' if weekday_index not in (4,5) else '22:40')+rng.randint(-900,900),'late_walk')
                    visit(agent['home'],release+duration(current,agent['home'],agent)+rng.randint(0,300),'return_home')
                else:
                    if weekday:
                        staff_no=[a['id'] for a in roster if a['role']!='student'].index(agent['id'])
                        office=pid(['B13','B12','B1','A5'][staff_no%4])
                        visit(office,base+sec('08:45')-rng.randint(0,600),'office',until=base+sec('12:00'),hard=True)
                        visit(weighted([(pid('第一饭堂'),1),(pid('第二饭堂'),1)],current),base+sec('12:25'),'staff_lunch',until=base+sec('13:10'))
                        visit(office,base+sec('13:55'),'office',until=base+sec('17:00'),hard=True)
                        visit(agent['home'],release+duration(current,agent['home'],agent)+rng.randint(0,600),'commute_home' if agent['group']=='commuter_staff' else 'return_home')
                    elif agent['group']=='D_staff':
                        visit(pid('图书馆'),base+sec('10:00'),'weekend_library',until=base+sec('11:45'))
                        visit(agent['home'],base+sec('12:20'),'return_home')
            agent['final_location']=current
        retry_counts={}
        for agent in roster:
            initial_bike=agent['bike_location']
            for attempt in range(64):
                lengths=(len(plans),len(lessons),len(meal_choices))
                rng.seed(cfg['seed']+agent['number']*1000003+attempt*32452843)
                try:
                    build_agent(agent)
                    if attempt:retry_counts[agent['id']]=attempt
                    break
                except RuntimeError as exc:
                    if 'Infeasible class transfer' not in str(exc) or attempt==63:raise
                    # Reject only optional daily choices that cannot fit the
                    # timetable; compulsory lessons and late permissions remain.
                    del plans[lengths[0]:];del lessons[lengths[1]:];del meal_choices[lengths[2]:]
                    agent['bike_location']=initial_bike
        plans.sort(key=lambda p:(p['depart'],p['id']))
        routes=ET.Element('routes')
        for i in range(5):ET.SubElement(routes,'vType',id=f'walk_{i}',vClass='pedestrian',maxSpeed=str(1.1+i*.1),speedFactor='1',speedDev='0')
        ET.SubElement(routes,'vType',id='study_bicycle',vClass='bicycle',maxSpeed='4.2',length='1.8',width='.65',accel='1.2',decel='3')
        agent_map={a['id']:a for a in roster}
        for plan in plans:
            cycle=plan.get('cycling');vehicle_id='bicycle_'+plan['id']
            if cycle:
                vehicle=ET.SubElement(routes,'vehicle',id=vehicle_id,type='study_bicycle',depart='triggered',
                                      departPos=str(cycle['start']['pos']),arrivalPos=str(cycle['end']['pos']))
                ET.SubElement(vehicle,'route',edges=' '.join(cycle['ride_edges']))
                ET.SubElement(vehicle,'param',key='asset_id',value=cycle['asset'])
            person=ET.SubElement(routes,'person',id=plan['id'],depart=str(plan['depart']),
                                 type='walk_'+str(round((agent_map[plan['agent']]['speed']-1.1)*10)),
                                 departPos=str(pmap[plan['origin']]['access']['pos']))
            if cycle:
                ET.SubElement(person,'walk',edges=' '.join(cycle['first']['edges']),arrivalPos=str(cycle['start']['pos']))
                ET.SubElement(person,'ride',attrib={'from':cycle['start']['edge'],'to':cycle['end']['edge'],'lines':vehicle_id,'arrivalPos':str(cycle['end']['pos'])})
                ET.SubElement(person,'walk',edges=' '.join(cycle['last']['edges']),arrivalPos=str(pmap[plan['destination']]['access']['pos']))
                continue
            for index,(origin,dest) in enumerate(plan['walks']):
                r=plan.get('chosen_routes',[route(x,y) for x,y in plan['walks']])[index]
                if not r['edges']:
                    # Same-venue delivery leg still needs a valid physical walk.
                    r={'edges':[pmap[origin]['access']['edge_id']]}
                ET.SubElement(person,'walk',edges=' '.join(r['edges']),arrivalPos=str(pmap[dest]['access']['pos']))
                if plan['pickup_wait'] and index==0:
                    a=pmap[dest]['access']
                    ET.SubElement(person,'stop',lane=a['lane_id'],endPos=str(a['pos']),duration=str(plan['pickup_wait']),actType='delivery_pickup')
        write_xml(out/'demand.rou.xml',routes)
        configuration=ET.Element('configuration')
        inputs=ET.SubElement(configuration,'input');ET.SubElement(inputs,'net-file',value='../scut_campus_ped.net.xml');ET.SubElement(inputs,'route-files',value='demand.rou.xml')
        time=ET.SubElement(configuration,'time');ET.SubElement(time,'begin',value='0');ET.SubElement(time,'end',value=str(days*86400+1))
        processing=ET.SubElement(configuration,'processing');ET.SubElement(processing,'pedestrian.model',value='striping')
        ET.SubElement(processing,'pedestrian.striping.jamtime',value='-1')
        outputs=ET.SubElement(configuration,'output')
        for key,value in [('tripinfo-output','tripinfo.xml.gz'),('tripinfo-output.write-unfinished','true'),
                          ('personroute-output','person_routes.xml.gz'),('person-summary-output','person_summary.xml.gz'),
                          ('fcd-output','trajectories.xml.gz'),('statistic-output','statistics.xml')]:ET.SubElement(outputs,key,value=value)
        reporting=ET.SubElement(configuration,'report');ET.SubElement(reporting,'no-step-log',value='true');ET.SubElement(reporting,'duration-log.statistics',value='true')
        random_section=ET.SubElement(configuration,'random_number');ET.SubElement(random_section,'seed',value=str(cfg['seed']))
        write_xml(out/'study.sumocfg',configuration)
        timetable=Counter(l['day'] for l in lessons if l['block']==4)
        assert len(roster)==population and all(len(a['evening_days'])==2 for a in students)
        assert max(timetable.values())-min(timetable.values())<=1
        assert all(pmap[l['venue']]['label']!='A5' and pmap[l['venue']]['label'] not in ['B1','B12','B13'] for l in lessons)
        assert all(l['block']<2 or l['block']==4 for l in lessons if (start_weekday+l['day'])%7==3)
        payload={'agents':roster,'plans':plans,'lessons':lessons,'meal_choices':meal_choices,'sample_counts':counts,
                 'evening_class_students_per_day':dict(timetable),'route_cache_size':len(route_cache),
                 'agent_activity_retries':retry_counts,'assumptions':cfg,'network_reference':str(study/'scut_campus_ped.net.xml')}
        (out/'activity_plan.json').write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':'))+'\n')
        print(json.dumps({'agents':len(roster),'sample_counts':counts,'trips':len(plans),'walk_stages':sum(len(p['walks']) for p in plans),
                          'cycling_trips':sum(bool(p.get('cycling')) for p in plans),
                          'evening_students_per_day':dict(timetable),'routes_checked':len(route_cache)},ensure_ascii=False))
    finally:
        traci.close();planner_log.close()


if __name__=='__main__':main()
