#!/usr/bin/env python3
"""Audit actual simulated stages and produce point counts and replay samples."""
import argparse
from collections import Counter,defaultdict
import csv
import gzip
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def main():
    ap=argparse.ArgumentParser();ap.add_argument('study',type=Path);ap.add_argument('--replicate',type=int,required=True)
    args=ap.parse_args();study=args.study.resolve();out=study/'output';run=out/f'run_{args.replicate:02d}'
    registry=json.loads((out/'campus_registry.json').read_text());point_map={p['id']:p for p in registry['points']}
    activity=json.loads((out/'activity_plan.json').read_text());plans={p['id']:p for p in activity['plans']}
    days=activity['assumptions']['days'];bins=days*96
    agents={a['id']:a for a in activity['agents']};by_agent=defaultdict(list);walks=[];events=[];trip_samples=defaultdict(list)
    pickup=[];meal_hours=[];ride_periods={};walks_by_trip=defaultdict(list)
    import random
    sampled_ids=set(random.Random(991).sample(sorted(agents),min(300,len(agents))))
    with gzip.open(run/'tripinfo.xml.gz','rb') as file:trips=ET.parse(file).getroot().findall('personinfo')
    for person in trips:
        plan=plans[person.get('id')];stages=person.findall('walk')
        ride_periods[plan['id']]=[[float(s.get('depart')),float(s.get('arrival'))] for s in person.findall('ride')]
        if plan.get('cycling'):
            transport=[s for s in person if s.tag in ('walk','ride')]
            first,last=transport[0],transport[-1]
            stage=ET.Element('walk',depart=first.get('depart'),arrival=last.get('arrival'),routeLength=str(sum(float(s.get('routeLength','0')) for s in transport)))
            stages=[stage]
        for i,(stage,pair) in enumerate(zip(stages,plan['walks'])):
            start=float(stage.get('depart'));end=float(stage.get('arrival'));a,b=pair
            walk={'trip':plan['id'],'index':i,'agent':plan['agent'],'group':plan['group'],'from':a,'to':b,
                  'depart':start,'arrival':end,'length':float(stage.get('routeLength')),'kind':plan['kind'],
                  'mode':'bicycle' if plan.get('cycling') else 'walk'}
            walks.append(walk);walks_by_trip[plan['id']].append(walk);by_agent[plan['agent']].append(walk)
            events.extend([(start,a,'departure',plan['agent'],plan['id']),(end,b,'arrival',plan['agent'],plan['id'])])
            if 'canteen' in plan['kind'] and i==0:
                clock=end%86400;valid=True
                if 'lunch' in plan['kind']:valid=11.5*3600<=clock<=13*3600
                elif 'dinner' in plan['kind']:valid=17*3600<=clock<=19*3600
                elif plan['kind']=='breakfast':valid=clock<=9*3600
                if not valid:meal_hours.append({'trip':plan['id'],'arrival':end,'kind':plan['kind']})
        if plan['pickup_wait']:
            pickup.append({'agent':plan['agent'],'trip':plan['id'],'gate':plan['pickup_gate'],
                           'start':float(stages[0].get('arrival')),'end':float(stages[1].get('depart')),
                           'seconds':float(stages[1].get('depart'))-float(stages[0].get('arrival'))})

    stays=defaultdict(list);overlaps=[];outside_trips={p['id'] for p in activity['plans'] if p.get('destination_outside')}
    for aid,agent in agents.items():
        ordered=sorted(by_agent[aid],key=lambda w:w['depart']);time=0;place=agent['home'];outside=agent['group']=='commuter_staff'
        for walk in ordered:
            if walk['depart']<time-1e-6:overlaps.append({'agent':aid,'trip':walk['trip'],'overlap_seconds':time-walk['depart']})
            if walk['depart']>time:stays[aid].append({'from':time,'until':walk['depart'],'venue':place,'outside':outside})
            if walk['from']!=place:raise ValueError('Unconnected activity chain '+aid)
            time=walk['arrival'];place=walk['to'];outside=walk['trip'] in outside_trips or (agent['group']=='commuter_staff' and place==agent['home'])
        stays[aid].append({'from':time,'until':days*86400,'venue':place,'outside':outside})
    late=[];early_leave=[];approved_late=[];approved_early=[];late_over_limit=[]
    for lesson in activity['lessons']:
        matching=[s for s in stays[lesson['agent']] if s['venue']==lesson['venue'] and s['from']<lesson['end'] and s['until']>lesson['start']]
        required_start=lesson['start']+(180 if lesson.get('approved_late') else 0)
        required_end=lesson.get('required_end',lesson['end'])
        if matching:
            actual_start=min(s['from'] for s in matching);actual_end=max(s['until'] for s in matching)
            if actual_start>lesson['start']+1 and lesson.get('approved_late'):
                approved_late.append({**lesson,'late_seconds':actual_start-lesson['start']})
                if actual_start>lesson['start']+180:late_over_limit.append(approved_late[-1])
            if actual_end<lesson['end']-1 and lesson.get('approved_early'):approved_early.append({**lesson,'early_seconds':lesson['end']-actual_end})
        valid=any(s['from']<=required_start+1 and s['until']>=required_end-1 for s in matching)
        if not valid:
            arrival=min((s['from'] for s in matching),default=lesson['end'])
            if arrival>required_start+1:late.append({**lesson,'late_seconds':arrival-lesson['start']})
            else:early_leave.append(lesson)
    # Building/gate occupancy comes from actual arrivals and next departures;
    # never equate a map reference coordinate with an installed sensor.
    occupancy=[[0]*bins for _ in registry['points']];point_index={p['id']:i for i,p in enumerate(registry['points'])}
    for aid,items in stays.items():
        for stay in items:
            if stay.get('outside'):continue
            begin=max(0,int(stay['from']//900));end=min(bins-1,int(stay['until']//900))
            for b in range(begin,end+1):
                instant=b*900+899
                if stay['from']<=instant<stay['until']:occupancy[point_index[stay['venue']]][b]+=1

    network=ET.parse(study/'scut_campus_ped.net.xml').getroot();net_edges={e.get('id'):e for e in network.findall('edge')}
    junction_to_point={p['node_id']:p['id'] for p in registry['points'] if p['category']=='intersection'}
    node_order=sorted(junction_to_point,key=len,reverse=True);internal={}
    for eid,edge in net_edges.items():
        if edge.get('function') is not None:
            for nid in node_order:
                if eid.startswith(':'+nid+'_'):internal[eid]=nid;break
    state={};positions=0;fcd_times=0
    with gzip.open(run/'trajectories.xml.gz','rb') as file:
        iterator=ET.iterparse(file,events=('start','end'));_,xml_root=next(iterator)
        for event,element in iterator:
            if event!='end' or element.tag!='timestep':continue
            t=float(element.get('time'));fcd_times+=1
            for person in element.iter('person'):
                tid=person.get('id');plan=plans.get(tid)
                if plan is None:raise ValueError('Unexpected trajectory id '+str(tid))
                positions+=1;edge_id=person.get('edge');x=float(person.get('x'));y=float(person.get('y'))
                samples=trip_samples[tid] if plan['agent'] in sampled_ids else None
                previous=state.get(tid,{})
                if samples is not None and (not samples or t-samples[-1][0]>=10 or edge_id!=previous.get('edge')):
                    samples.append([int(t),round(x*10),round(y*10)])
                else:previous['last_sample']=[int(t),round(x*10),round(y*10)]
                node=internal.get(edge_id)
                before=previous.get('normal_edge')
                if node is None and edge_id in net_edges and net_edges[edge_id].get('function') is None:
                    if before and before!=edge_id:
                        a,b=net_edges[before],net_edges[edge_id]
                        common=set([a.get('from'),a.get('to')])&set([b.get('from'),b.get('to')])
                        node=next((v for v in common if v in junction_to_point),None)
                    previous['normal_edge']=edge_id
                if not (run/'junction_events.csv.gz').exists() and node and node!=previous.get('last_counted_node'):
                    events.append((t,junction_to_point[node],'pass',plan['agent'],tid));previous['last_counted_node']=node
                # A new normal road away from the last junction permits a
                # genuine later revisit, without repeated counts while waiting.
                if edge_id in net_edges and net_edges[edge_id].get('function') is None:
                    edge=net_edges[edge_id]
                    if previous.get('last_counted_node') not in [edge.get('from'),edge.get('to')]:previous['last_counted_node']=None
                previous.update(edge=edge_id,last_sample=[int(t),round(x*10),round(y*10)])
                state[tid]=previous
            element.clear();xml_root.clear()
    for tid,previous in state.items():
        last=previous.get('last_sample')
        if tid in trip_samples and trip_samples[tid] and last and last!=trip_samples[tid][-1]:trip_samples[tid].append(last)
    assert set(trip_samples)=={p['id'] for p in plans.values() if p['agent'] in sampled_ids},'Missing sampled FCD trips'
    if (run/'junction_events.csv.gz').exists():
        with gzip.open(run/'junction_events.csv.gz','rt') as f:
            for row in csv.DictReader(f):events.append((float(row['time_s']),row['point_id'],'pass',row['agent'],row['trip']))
        stream_report=json.loads((run/'fcd_stream_report.json').read_text())
        positions=stream_report['full_population_fcd_positions_processed'];fcd_times=stream_report['full_population_fcd_timesteps']
    counts=defaultdict(lambda:[0,0,0]);totals=defaultdict(Counter)
    for t,pid,kind,agent,tid in events:
        b=int(t//900)
        if not 0<=b<bins:continue
        idx={'arrival':0,'departure':1,'pass':2}[kind]
        counts[(pid,b)][idx]+=1;totals[pid][kind]+=1
    with gzip.open(run/'point_events.csv.gz','wt',newline='',encoding='utf-8') as file:
        writer=csv.writer(file);writer.writerow(['time_s','point_id','event','agent','trip'])
        writer.writerows((f'{t:.3f}',pid,kind,aid,tid) for t,pid,kind,aid,tid in sorted(events))
    with gzip.open(run/'point_counts_15min.csv.gz','wt',newline='',encoding='utf-8-sig') as file:
        writer=csv.writer(file);writer.writerow(['bin_start_s','day','clock','point_id','label','latitude','longitude','arrivals','departures','passes','occupancy_at_bin_end'])
        for p in registry['points']:
            for b in range(bins):
                t=b*900;v=counts[(p['id'],b)]
                writer.writerow([t,t//86400+1,f'{int(t%86400//3600):02d}:{int(t%3600//60):02d}',p['id'],p['label'],p['lat'],p['lon'],*v,occupancy[point_index[p['id']]][b]])
    # Training export uses all people, five-minute bins and true calendar dates.
    from datetime import date,timedelta
    training_bins=days*288;five_counts=defaultdict(lambda:[0,0,0]);five_occupancy=defaultdict(lambda:[0]*training_bins)
    for t,pid,kind,aid,tid in events:
        b=int(t//300)
        if 0<=b<training_bins:five_counts[(pid,b)][{'arrival':0,'departure':1,'pass':2}[kind]]+=1
    for aid,items in stays.items():
        for stay in items:
            if stay.get('outside'):continue
            for b in range(max(0,int(stay['from']//300)),min(training_bins-1,int(stay['until']//300))+1):
                if stay['from']<=b*300+299<stay['until']:five_occupancy[stay['venue']][b]+=1
    start_date=date.fromisoformat(activity['assumptions']['start_date'])
    with gzip.open(run/'training_points_5min.csv.gz','wt',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f);writer.writerow(['date','weekday','minute_of_day','point_id','latitude','longitude','arrivals','departures','passes','occupancy_at_bin_end','population','synthetic'])
        for p in registry['points']:
            for b in range(training_bins):
                day=start_date+timedelta(days=b//288);writer.writerow([day.isoformat(),day.weekday(),b%288*5,p['id'],p['lat'],p['lon'],*five_counts[(p['id'],b)],five_occupancy[p['id']][b],len(agents),1])
    with gzip.open(run/'journey_ledger.csv.gz','wt',encoding='utf-8',newline='') as f:
        writer=csv.writer(f);writer.writerow(['agent','group','trip','stage','origin','destination','depart_s','arrival_s','route_length_m','kind','mode'])
        writer.writerows([w['agent'],w['group'],w['trip'],w['index'],w['from'],w['to'],w['depart'],w['arrival'],w['length'],w['kind'],w['mode']] for w in walks)
    tracks=[]
    for plan in activity['plans']:
        if plan['agent'] not in sampled_ids:continue
        actual=walks_by_trip[plan['id']]
        tracks.append({'id':plan['id'],'agent':plan['agent'],'group':plan['group'],'kind':plan['kind'],'mode':'bicycle' if plan.get('cycling') else 'walk',
                       'origin':plan['origin'],'destination':plan['destination'],
                       'depart':actual[0]['depart'],'arrival':actual[-1]['arrival'],
                       'ride_periods':ride_periods[plan['id']],'samples':trip_samples[plan['id']]})
    report=json.loads((run/'run_report.json').read_text())
    report.update({'route_and_schedule_validation_pending':False,'overlapping_agent_trips':len(overlaps),
                   'class_late_arrivals':len(late)+len(approved_late),'unapproved_or_excess_late_arrivals':len(late),
                   'approved_late_arrivals':len(approved_late),'max_approved_late_seconds':max([x['late_seconds'] for x in approved_late]+[0]),
                   'approved_noon_early_exits':len(approved_early),'max_noon_early_seconds':max([x['early_seconds'] for x in approved_early]+[0]),
                   'class_early_leaves':len(early_leave),'meal_window_violations':len(meal_hours),
                   'training_bins_minutes':5,'trajectory_sample_size':len(sampled_ids),'coordinate_points':len(registry['points']),'fcd_position_records':positions,'fcd_timesteps':fcd_times,
                   'junction_pass_events':sum(1 for e in events if e[2]=='pass'),
                   'ready_for_user_review':not overlaps and not late and not early_leave and not late_over_limit and not meal_hours and not report['warnings']})
    report['total_student_courses']=len(activity['lessons'])
    report['actual_late_share']=len(approved_late)/len(activity['lessons'])
    report['noon_course_attendances']=sum(l['block']==1 for l in activity['lessons'])
    report['actual_noon_early_share']=len(approved_early)/max(1,report['noon_course_attendances'])
    report['actual_bicycle_riders']=len({p['agent'] for p in activity['plans'] if p.get('cycling')})
    (run/'validation_details.json').write_text(json.dumps({'overlaps':overlaps,'late_classes':late,'early_leaves':early_leave,'meal_window_violations':meal_hours,'approved_late':approved_late,'approved_early':approved_early},ensure_ascii=False,indent=2)+'\n')
    (run/'run_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    data={'report':report,'agents':[a for a in activity['agents'] if a['id'] in sampled_ids],'tracks':tracks,'stays':{k:v for k,v in stays.items() if k in sampled_ids},'pickup':pickup,
          'lessons':[x for x in activity['lessons'] if x['agent'] in sampled_ids],'meal_choices':[x for x in activity['meal_choices'] if x['agent'] in sampled_ids],'point_totals':totals,
          'point_bins':{p['id']:[[*(counts[(p['id'],b)]),occupancy[point_index[p['id']]][b]] for b in range(bins)] for p in registry['points']},
          'assumptions':activity['assumptions'],'sampled_trajectories':len(sampled_ids)<len(agents),'trajectory_sample_size':len(sampled_ids),'total_population':len(agents)}
    with gzip.open(run/'replay_data.json.gz','wt',encoding='utf-8') as file:json.dump(data,file,ensure_ascii=False,separators=(',',':'))
    print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
    if not report['ready_for_user_review']:raise SystemExit('Actual-stage validation failed; inspect validation_details.json')


if __name__=='__main__':main()
