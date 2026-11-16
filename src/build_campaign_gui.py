#!/usr/bin/env python3
"""Build a compact 14-day dashboard, loading 300-person replay one day at a time."""
import argparse,collections,gzip,json,shutil,tarfile
from pathlib import Path

def encode(data):return json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
def main():
    ap=argparse.ArgumentParser();ap.add_argument('source',type=Path);ap.add_argument('backups',type=Path);ap.add_argument('destination',type=Path);args=ap.parse_args();source=args.source.resolve();target=args.destination.resolve()
    target.mkdir(parents=True,exist_ok=True);gui=target/'gui';shutil.copytree(source/'gui',gui,dirs_exist_ok=True,ignore=shutil.ignore_patterns('data.js','days'))
    registry=json.loads((source/'output/campus_registry.json').read_text());runs=[]
    for rep in [1,2]:
        run=None;reports=[];totals=collections.defaultdict(collections.Counter)
        folder=args.backups/f'rep{rep:02d}';audit=json.loads((folder/'input_quality_audit.json').read_text())
        for day in range(1,15):
            receipt=json.loads((folder/f'day_{day:02d}.json').read_text());assert receipt['ready']
            with tarfile.open(folder/f'day_{day:02d}.tar.gz','r|gz') as tar:
                for member in tar:
                    if member.name=='output/run_01/replay_data.json.gz':
                        data=json.loads(gzip.decompress(tar.extractfile(member).read()).decode('utf-8'))
                        break
                else:raise RuntimeError('Missing daily replay')
            assert data['report']['ready_for_user_review'];reports.append(data['report'])
            if run is None:
                run={k:data[k] for k in ['report','agents','assumptions','total_population','trajectory_sample_size','sampled_trajectories']}
                run.update(tracks=[],stays={},pickup=[],lessons=[],meal_choices=[],point_bins={p['id']:[] for p in registry['points']},lazyReplay=True,day_files=[])
            for pid,bins in data['point_bins'].items():run['point_bins'][pid].extend(bins)
            for pid,counts in data['point_totals'].items():totals[pid].update(counts)
            offset=(day-1)*86400
            for t in data['tracks']:
                t['id']+=f'_d{day:02d}';t['depart']+=offset;t['arrival']+=offset
                for sample in t['samples']:sample[0]+=offset
                for period in t['ride_periods']:period[0]+=offset;period[1]+=offset
            for stays in data['stays'].values():
                for stay in stays:stay['from']+=offset;stay['until']+=offset
            for pickup in data['pickup']:pickup['trip']+=f'_d{day:02d}';pickup['start']+=offset;pickup['end']+=offset
            relative=f'days/rep{rep:02d}-day{day:02d}.js';run['day_files'].append(relative);(gui/'days').mkdir(exist_ok=True)
            (gui/relative).write_text(f'window.CAMPUS_DAY_DATA({rep-1},{day-1},'+encode({k:data[k] for k in ['tracks','stays','pickup']})+');\n')
        report={**reports[0],'days':14,'daily_trip_counts':[r['sumo_person_trips'] for r in reports],'ready_for_user_review':True,'actual_bicycle_riders':audit['distinct_planned_bicycle_riders'],'wall_seconds':sum(r['wall_seconds'] for r in reports),'daily_reports':reports}
        sums=['sumo_person_trips','walk_stages','class_late_arrivals','fcd_timesteps','bicycle_ride_stages','pickup_events','approved_late_arrivals','approved_noon_early_exits','overlapping_agent_trips','unapproved_or_excess_late_arrivals','class_early_leaves','meal_window_violations','total_student_courses','noon_course_attendances','fcd_position_records','junction_pass_events']
        for field in sums:report[field]=sum(r.get(field,0) for r in reports)
        for field in ['max_approved_late_seconds','max_noon_early_seconds','peak_memory_mb']:report[field]=max(r.get(field,0) for r in reports)
        report['replicate']=rep;report['ended_utc']=max(r['ended_utc'] for r in reports)
        report['pickup_wait_min_s']=min(r['pickup_wait_min_s'] for r in reports);report['pickup_wait_max_s']=max(r['pickup_wait_max_s'] for r in reports)
        report['actual_late_share']=report['approved_late_arrivals']/max(1,report['total_student_courses'])
        report['actual_noon_early_share']=report['approved_noon_early_exits']/max(1,report['noon_course_attendances'])
        report['evening_class_counts']={str(index):sum(r['evening_class_counts'].values()) for index,r in enumerate(reports)}
        run.update(report=report,point_totals=totals);run['assumptions']={**run['assumptions'],'days':14};runs.append(run)
    (gui/'data.js').write_text('window.STUDY_DATA='+encode({'registry':registry,'runs':runs})+';\n')
    print(json.dumps({'gui':str(gui),'initial_payload_bytes':(gui/'data.js').stat().st_size,'replay_day_files':28},ensure_ascii=False))
if __name__=='__main__':main()
