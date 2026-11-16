#!/usr/bin/env python3
"""Export verified daily training tables and compact auditable GitHub results."""
import argparse,csv,gzip,hashlib,json,shutil,tarfile
from pathlib import Path

def main():
    ap=argparse.ArgumentParser();ap.add_argument('backups',type=Path);ap.add_argument('results',type=Path);ap.add_argument('--require-complete',action='store_true');args=ap.parse_args();summary=[]
    wanted={'run_report.json','training_points_5min.csv.gz','point_counts_15min.csv.gz'}
    for rep in [1,2]:
        source=args.backups/f'rep{rep:02d}';target=args.results/f'rep{rep:02d}';target.mkdir(parents=True,exist_ok=True)
        manifests=sorted(source.glob('day_*.json'))
        if args.require_complete:assert len(manifests)==14 and (source/'backup_receipt.json').exists(),'Incomplete backup'
        for path in manifests:
            m=json.loads(path.read_text());assert m['ready'];day=target/f"day{m['day']:02d}";day.mkdir(exist_ok=True)
            shutil.copy2(path,day/'backup_manifest.json')
            if not all((day/name).exists() for name in wanted):
                with tarfile.open(source/m['archive'],'r|gz') as tar:
                    for member in tar:
                        name=Path(member.name).name
                        if member.name.startswith('output/run_01/') and name in wanted:
                            (day/name).write_bytes(tar.extractfile(member).read())
            report=json.loads((day/'run_report.json').read_text());assert report['ready_for_user_review']
            summary.append({'replicate':rep,'day':m['day'],'date':m['date'],'seed':report['seed'],'population':report['agents'],'trips':report['sumo_person_trips'],'bicycle_riders':report['actual_bicycle_riders'],'pickup_events':report['pickup_events'],'overlaps':report['overlapping_agent_trips'],'excess_late':report['unapproved_or_excess_late_arrivals'],'early_leave_violations':report['class_early_leaves'],'meal_window_violations':report['meal_window_violations'],'simulation_wall_seconds':report['wall_seconds'],'native_warnings':len(report['warnings'])})
        if (source/'input_quality_audit.json').exists():shutil.copy2(source/'input_quality_audit.json',target/'input_quality_audit.json')
        if args.require_complete:
            header=None;rows=0
            with gzip.open(target/'training_points_5min_all14days.csv.gz','wt',encoding='utf-8-sig',newline='') as out:
                writer=csv.writer(out)
                for day in sorted(target.glob('day??')):
                    with gzip.open(day/'training_points_5min.csv.gz','rt',encoding='utf-8-sig',newline='') as f:
                        reader=csv.reader(f);columns=next(reader)
                        if header is None:header=columns;writer.writerow(columns)
                        assert columns==header
                        for row in reader:writer.writerow(row);rows+=1
            assert rows==221*288*14,rows
            shutil.copy2(source/'campaign_manifest.json',target/'campaign_manifest.json')
            shutil.copy2(source/'backup_receipt.json',target/'backup_receipt.json')
    if summary:
        with (args.results/'daily_summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(summary[0]));writer.writeheader();writer.writerows(summary)
        status={'verified_run_days':len(summary),'total_person_tasks':sum(s['trips'] for s in summary),'all_structural_checks_passed':all(not any(s[k] for k in ['overlaps','excess_late','early_leave_violations','meal_window_violations','native_warnings']) for s in summary),'source':'Synthetic activity-flow simulation, not sensor measurements','full_archives_location':str(args.backups.resolve())}
        (args.results/'summary.json').write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n');print(json.dumps(status,ensure_ascii=False))

if __name__=='__main__':main()
