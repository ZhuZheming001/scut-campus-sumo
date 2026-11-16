#!/usr/bin/env python3
"""Create distinct daily inputs with fixed identities and continuous bike assets."""
import argparse,datetime,json,subprocess,sys,hashlib
from pathlib import Path

def main():
    ap=argparse.ArgumentParser();ap.add_argument('study',type=Path);ap.add_argument('--days',type=int,default=14);args=ap.parse_args()
    root=args.study.resolve();assert args.days==14
    base=json.loads((root/'study_config.json').read_text());profile_seed=base['seed'];start=datetime.date.fromisoformat(base['start_date'])
    locations={};hashes=[]
    version=hashlib.sha256(b''.join((root/'src'/name).read_bytes() for name in ['build_demand.py','cycling.py','route_choices.py','dining.py'])).hexdigest()
    for index in range(args.days):
        day=root/f'day_{index+1:02d}';day.mkdir(exist_ok=True);(day/'output').mkdir(exist_ok=True)
        for name in ['src','scut_campus_ped.net.xml','campus-boundary-rings.json']:
            link=day/name
            if not link.exists():link.symlink_to(root/name,target_is_directory=name=='src')
        for name in ['campus_registry.json','collection_points_detailed.csv']:
            link=day/'output'/name
            if not link.exists():link.symlink_to(root/'output'/name)
        cfg={**base,'seed':profile_seed+index*1009,'profile_seed':profile_seed,'week_index':index//7,
             'start_date':(start+datetime.timedelta(days=index)).isoformat(),'sample_population':18700,'days':1,'stream_fcd':True,'initial_bike_locations':locations,'pedestrian_model':'nonInteracting','production_day':index+1,'generator_sha256':version}
        (day/'study_config.json').write_text(json.dumps(cfg,ensure_ascii=False,indent=2)+'\n')
        existing=day/'output/activity_plan.json'
        reuse=existing.exists() and json.loads(existing.read_text())['assumptions'].get('generator_sha256')==version
        if not reuse:
            with (day/'build.log').open('w') as log:subprocess.run([sys.executable,'-B',str(root/'src/build_demand.py'),str(day)],check=True,stdout=log,stderr=subprocess.STDOUT)
        plan=json.loads((day/'output/activity_plan.json').read_text());locations={a['id']:a['bike_location'] for a in plan['agents'] if a['bicycle_access']=='private'}
        digest=hashlib.sha256((day/'output/activity_plan.json').read_bytes()).hexdigest();assert digest not in hashes;hashes.append(digest)
        print(json.dumps({'day':index+1,'date':cfg['start_date'],'seed':cfg['seed'],'trips':len(plan['plans']),'input_sha256':digest}),flush=True)
        del plan
    (root/'daily_inputs.json').write_text(json.dumps({'profile_seed':profile_seed,'days':14,'daily_plan_sha256':hashes,'unique_days':len(set(hashes))},indent=2)+'\n')

if __name__=='__main__':main()
