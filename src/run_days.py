#!/usr/bin/env python3
"""Continue a passed day-one pilot through day 14, validating every day."""
import argparse,datetime,hashlib,json,os,subprocess,sys,tarfile,time
from pathlib import Path

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1048576),b''):h.update(block)
    return h.hexdigest()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('study',type=Path);args=ap.parse_args();root=args.study.resolve()
    assert (root/'continue.approved').exists(),'Day-one review gate has not been opened'
    inputs=json.loads((root/'daily_inputs.json').read_text());assert inputs['unique_days']==14
    artifacts=root/'artifacts';artifacts.mkdir(exist_ok=True);start=time.monotonic()
    def status(**values):
        values['updated_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
        (root/'campaign_status.json.tmp').write_text(json.dumps(values)+'\n');os.replace(root/'campaign_status.json.tmp',root/'campaign_status.json')
    completed=[]
    try:
        for day_index in range(1,15):
            day=root/f'day_{day_index:02d}';run=day/'output/run_01';report_file=run/'run_report.json'
            status(state='running',day=day_index,completed_days=len(completed))
            if not report_file.exists():
                with (day/'campaign.log').open('w') as log:
                    for name in ['run_study.py','analyze_run.py']:
                        subprocess.run([sys.executable,'-B',str(root/'src'/name),str(day),'--replicate','1'],check=True,stdout=log,stderr=subprocess.STDOUT,timeout=3600)
            report=json.loads(report_file.read_text())
            assert report.get('ready_for_user_review') is True,'Day validation failed: '+str(day_index)
            assert report['agents']==18700 and report['days']==1
            assert report.get('pedestrian_model')=='nonInteracting'
            archive=artifacts/f'day_{day_index:02d}.tar.gz'
            if not archive.exists():
                staging=archive.with_suffix('.tmp')
                with tarfile.open(staging,'w:gz',compresslevel=3,dereference=True) as tar:
                    for relative in ['study_config.json','output/activity_plan.json','output/demand.rou.xml','output/study.sumocfg','output/run_01']:
                        tar.add(day/relative,arcname=relative)
                os.replace(staging,archive)
            cfg=json.loads((day/'study_config.json').read_text())
            manifest={'day':day_index,'date':cfg['start_date'],'seed':cfg['seed'],'population':18700,'archive':archive.name,'archive_bytes':archive.stat().st_size,'archive_sha256':sha(archive),'activity_plan_sha256':sha(day/'output/activity_plan.json'),'generator_sha256':cfg['generator_sha256'],'network_sha256':sha(root/'scut_campus_ped.net.xml'),'ready':True}
            (artifacts/f'day_{day_index:02d}.json').write_text(json.dumps(manifest,indent=2)+'\n')
            completed.append(manifest)
            status(state='running',day=day_index,completed_days=len(completed),wall_seconds=round(time.monotonic()-start))
            print(json.dumps(manifest),flush=True)
        (root/'campaign_manifest.json').write_text(json.dumps({'days':completed,'unique_daily_plans':len({x['activity_plan_sha256'] for x in completed}),'all_passed':True},indent=2)+'\n')
        status(state='complete',completed_days=14,wall_seconds=round(time.monotonic()-start))
    except BaseException as exc:
        status(state='failed',completed_days=len(completed),error=str(exc)[:250]);raise

if __name__=='__main__':main()
