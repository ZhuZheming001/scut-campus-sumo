#!/usr/bin/env python3
"""Audit actual behavioral differences, residence and weekly schedules."""
import argparse,hashlib,json
from collections import Counter,defaultdict
from pathlib import Path

def main():
    ap=argparse.ArgumentParser();ap.add_argument('study',type=Path);args=ap.parse_args();root=args.study.resolve()
    first_roster=None;daily=[];all_fingerprints=[];weekly_evenings=[Counter(),Counter()];all_riders=set()
    for day in range(1,15):
        activity=json.loads((root/f'day_{day:02d}/output/activity_plan.json').read_text());agents=activity['agents']
        roster={(a['id'],a['home'],a['group'],a['bicycle_access']) for a in agents}
        if first_roster is None:first_roster=roster
        assert roster==first_roster and len(roster)==18700,'Population / home / bicycle ownership drift'
        assert Counter(a['group'] for a in agents)=={'C_student':11900,'E_student':6000,'D_staff':300,'commuter_staff':500}
        home_counts=Counter(a['home'] for a in agents if a['group']=='C_student');assert len(home_counts)==17 and set(home_counts.values())=={700}
        home_counts=Counter(a['home'] for a in agents if a['group']=='E_student');assert len(home_counts)==3 and set(home_counts.values())=={2000}
        assert Counter(a['bicycle_access'] for a in agents)=={'private':2805,'shared':1870,'none':14025}
        fingerprints=defaultdict(hashlib.sha256);bridge=Counter();e_first=Counter();meals=defaultdict(Counter)
        points=json.loads((root/'output/campus_registry.json').read_text())['points'];labels={p['id']:p['label'] for p in points}
        for p in activity['plans']:
            signature=[p['kind'],p['origin'],p['destination'],p['depart'],p.get('pickup_wait'),[r['edges'] for r in p.get('chosen_routes',[])],bool(p.get('cycling'))]
            fingerprints[p['agent']].update(json.dumps(signature,separators=(',',':')).encode())
            for r in p.get('chosen_routes',[]):
                if r.get('bridge'):bridge[r['bridge']]+=1
                if labels[p['origin']] in ['E1','E2','E3'] and labels[p['destination']]=='第一饭堂' and r.get('bridge'):e_first[r['bridge']]+=1
            if p.get('cycling'):all_riders.add(p['agent'])
        for m in activity['meal_choices']:meals[m['meal']][m['choice']]+=1
        for lesson in activity['lessons']:
            if lesson['block']==4:weekly_evenings[(day-1)//7][lesson['agent']]+=1
        all_fingerprints.append({a['id']:fingerprints[a['id']].hexdigest() for a in agents})
        daily.append({'day':day,'date':activity['assumptions']['start_date'],'trip_count':len(activity['plans']),'meal_choices':dict(meals),'bridge_choices':dict(bridge),'E_to_first_canteen_bridges':dict(e_first),'optional_activity_retries':sum(activity.get('agent_activity_retries',{}).values())})
        del activity
    assert all(len(w)==17900 and set(w.values())=={2} for w in weekly_evenings),'Each student needs exactly two evening classes per week'
    repeat=[]
    for index in range(7):
        count=sum(all_fingerprints[index][a]==all_fingerprints[index+7][a] for a in all_fingerprints[index]);repeat.append({'weekday':index,'identical_whole_day_agent_schedules':count,'share':count/18700})
    report={'population_and_residence_stable':True,'bicycle_ownership_stable':True,'two_evening_classes_each_week':True,'unique_daily_schedules_checked_beyond_metadata':True,'same_weekday_behavior_comparisons':repeat,'daily':daily,'distinct_planned_bicycle_riders':len(all_riders)}
    (root/'input_quality_audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k!='daily'},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
