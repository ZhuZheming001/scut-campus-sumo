#!/usr/bin/env python3
"""Run only the approved 100-agent seven-day test in a fresh output folder."""
from collections import Counter
from dispatch import run_dispatch
import argparse
import datetime
import gzip
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import time
import xml.etree.ElementTree as ET


def main():
    ap=argparse.ArgumentParser();ap.add_argument('study',type=Path);ap.add_argument('--replicate',type=int,required=True)
    args=ap.parse_args();study=args.study.resolve();cfg=json.loads((study/'study_config.json').read_text())
    assert (cfg['sample_population']==100 and cfg['days']==7) or (cfg['sample_population']==18700 and 1<=cfg['days']<=7)
    plan=json.loads((study/'output/activity_plan.json').read_text())
    assert len(plan['agents'])==cfg['sample_population']
    folder=study/'output'/f'run_{args.replicate:02d}';folder.mkdir(exist_ok=False)
    paths={'tripinfo-output':'tripinfo.xml.gz','personroute-output':'person_routes.xml.gz',
           'person-summary-output':'person_summary.xml.gz','fcd-output':'trajectories.pipe' if cfg.get('stream_fcd') else 'trajectories.xml.gz','statistic-output':'statistics.xml'}
    command=['sumo','-c',str(study/'output/study.sumocfg'),'--error-log',str(folder/'sumo_errors.log'),'--precision','3','--precision.geo','8',
             '--pedestrian.model',cfg.get('pedestrian_model','striping'),'--person-device.fcd.period',str(cfg.get('fcd_period_seconds',1)),'--seed',str(cfg['seed'])]
    for option,name in paths.items():command.extend(['--'+option,str(folder/name)])
    (folder/'running.json').write_text(json.dumps({'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'seed':cfg['seed'],'agents':cfg['sample_population'],'days':cfg['days'],'command':command},indent=2)+'\n')
    print('Starting replicate',args.replicate,'agents',cfg['sample_population'],'days',cfg['days'],'seed',cfg['seed'],flush=True)
    start=time.monotonic()
    worker=None
    if cfg.get('stream_fcd'):
        os.mkfifo(folder/'trajectories.pipe')
        worker=subprocess.Popen(['python3','-B',str(study/'src/stream_fcd.py'),str(study),str(folder)],stderr=(folder/'fcd_stream.log').open('w'))
    try:run_dispatch(study,folder,command,plan)
    finally:
        if worker:
            try:worker.wait(timeout=60)
            except subprocess.TimeoutExpired:worker.terminate();worker.wait();raise
    if worker and worker.returncode:raise RuntimeError('FCD stream processor failed')
    if worker:(folder/'trajectories.pipe').unlink()
    elapsed=time.monotonic()-start
    text=(folder/'sumo.log').read_text()
    if (folder/'sumo_errors.log').exists():text+='\n'+(folder/'sumo_errors.log').read_text()
    if (study/'pilot-flow.log').exists():text+='\n'+(study/'pilot-flow.log').read_text()
    plan_map={p['id']:p for p in plan['plans']}
    expected=set(plan_map);people=[];walks=[];rides=[];pickup_durations=[]
    with gzip.open(folder/'tripinfo.xml.gz','rb') as f:
        root=ET.parse(f).getroot()
    for person in root.findall('personinfo'):
        people.append(person.get('id'));stages=person.findall('walk');walks.extend(stages)
        rides.extend(person.findall('ride'))
        if plan_map[person.get('id')]['pickup_wait']:
            waiting=float(stages[1].get('depart'))-float(stages[0].get('arrival'))
            pickup_durations.append(waiting)
    assert set(people)==expected and len(people)==len(expected),(len(people),len(expected))
    assert all(float(w.get('arrival','-1'))>=0 for w in walks),'Unfinished walks'
    assert len(walks)==sum(2 if p.get('cycling') else len(p['walks']) for p in plan['plans'])
    assert len(rides)==sum(bool(p.get('cycling')) for p in plan['plans'])
    assert all(float(s.get('arrival','-1'))>=0 for s in rides)
    assert all(179<=v<=602 for v in pickup_durations),(min(pickup_durations),max(pickup_durations))
    warnings=[line for line in text.splitlines() if 'Warning:' in line or 'Error:' in line]
    report={'replicate':args.replicate,'seed':cfg['seed'],'agents':cfg['sample_population'],'days':cfg['days'],'design_population':cfg['design_population'],
            'pedestrian_model':cfg.get('pedestrian_model','striping'),'sample_groups':plan['sample_counts'],'sumo_person_trips':len(people),'walk_stages':len(walks),
            'all_walks_arrived':True,'warnings':warnings,'wall_seconds':round(elapsed,3),
            'bicycle_ride_stages':len(rides),'all_rides_arrived':True,
            'bicycle_ownership':dict(Counter(a['bicycle_access'] for a in plan['agents'])),
            'peak_memory_mb':round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss/1024,2),
            'pickup_events':len(pickup_durations),'pickup_wait_min_s':min(pickup_durations),
            'pickup_wait_max_s':max(pickup_durations),'evening_class_counts':plan['evening_class_students_per_day'],
            'sumo_version':subprocess.check_output(['sumo','--version'],text=True).splitlines()[0],
            'network_sha256':hashlib.sha256((study/'scut_campus_ped.net.xml').read_bytes()).hexdigest(),
            'ended_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'large_run_started':cfg['sample_population']==18700,'route_and_schedule_validation_pending':True}
    (folder/'run_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)


if __name__=='__main__':main()
