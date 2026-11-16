#!/usr/bin/env python3
"""Finish local exports, full replay deployment and GitHub after verified backups.
All actions are for the already-authorized two-week experiment. This program
never shuts down a host; backup_campaign owns that guarded step.
"""
import argparse,datetime,json,os,shutil,socket,subprocess,tarfile,time
from pathlib import Path

def main():
    ap=argparse.ArgumentParser();ap.add_argument('source',type=Path);ap.add_argument('backups',type=Path);ap.add_argument('destination',type=Path);args=ap.parse_args();source=args.source.resolve();backups=args.backups.resolve();destination=args.destination.resolve();deadline=time.monotonic()+6*3600
    status=backups/'finalization_status.json'
    def checkpoint(phase,**extra):status.write_text(json.dumps({'phase':phase,'updated_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),**extra},ensure_ascii=False,indent=2)+'\n');print(phase,flush=True)
    def run(command,**options):return subprocess.run(command,check=True,**options)
    checkpoint('waiting_for_all_verified_backups')
    while not all((backups/f'rep{rep:02d}'/'shutdown_receipt.txt').exists() for rep in [1,2]):
        if time.monotonic()>deadline:raise TimeoutError('Waiting for verified backup completion')
        time.sleep(20)
    for rep in [1,2]:
        folder=backups/f'rep{rep:02d}';receipt=json.loads((folder/'backup_receipt.json').read_text());assert receipt['verified_days']==14 and receipt['all_archive_sha256_verified']
        assert len(list(folder.glob('day_*.tar.gz')))==14
    checkpoint('exporting_all_training_data')
    run(['python3',str(source/'src/export_campaign_results.py'),str(backups),str(source/'results/18700-14d'),'--require-complete'])
    checkpoint('building_full_fourteen_day_replay')
    run(['python3',str(source/'src/build_campaign_gui.py'),str(source),str(backups),str(destination)])
    archive=backups/'gui-final.tar.gz'
    with tarfile.open(archive,'w:gz',compresslevel=3) as tar:
        for p in sorted((destination/'gui').iterdir()):tar.add(p,arcname=p.name)
    checkpoint('deploying_full_replay')
    app_socket='/private/tmp/huayuan-app-twin-recovered-ssh'
    auth=['-o','ControlPath='+app_socket,'-o','BatchMode=yes','-o','ConnectTimeout=15','-o','UserKnownHostsFile=/private/tmp/huayuan-app-study-known-hosts']
    run(['scp',*auth,str(archive),str(source/'src/deploy_gui.py'),'root@47.112.210.136:/tmp/'],timeout=900)
    deploy=run(['ssh',*auth,'root@47.112.210.136','python3 -B /tmp/deploy_gui.py /tmp/gui-final.tar.gz'],capture_output=True,text=True,timeout=180)
    (backups/'final_gui_deployment.json').write_text(deploy.stdout)
    checks=run(['ssh',*auth,'root@47.112.210.136',"python3 -B -"],input="import urllib.request,json\nurls=['https://huayuan.zheming.cloud/twin/','https://huayuan.zheming.cloud/twin/days/rep01-day14.js','https://huayuan.zheming.cloud/twin/days/rep02-day14.js','https://zheming.cloud/huayuan-api/api/v1/health']\nfor url in urls:\n r=urllib.request.urlopen(url,timeout=20);assert r.status==200;print(url,r.status);r.close()\n",capture_output=True,text=True,timeout=120)
    (backups/'final_http_checks.txt').write_text(checks.stdout)
    checkpoint('updating_private_github')
    readme=source/'results/18700-14d/README.md';readme.write_text('''# 18700人 ×14天 ×2组

两组均按日通过结构校验并完成Mac端SHA-256备份，使用独立种子和连续身份。全人口5分钟训练表在各rep目录的training_points_5min_all14days.csv.gz；分日表和原始备份哈希保留。完整压缩包保存在Mac的.local/twin-18700-14d-results，不加入Git。

线上完整回放：https://huayuan.zheming.cloud/twin/ ，按日加载固定300人的抽样轨迹，点位统计覆盖18700人。活动流仿真未模拟人与人的物理推挤，容量、夜间尾部和排队仍需实测校准；不能当作真实校园测量。
''')
    paths=['src/export_campaign_results.py','src/build_campaign_gui.py','src/finalize_campaign.py','launch_gui.py','results']
    run(['git','add',*paths],cwd=source)
    if subprocess.run(['git','diff','--cached','--quiet'],cwd=source).returncode:
        run(['git','commit','-m','Complete two verified 18700-person fourteen-day datasets and full replay'],cwd=source)
    for attempt in range(3):
        result=subprocess.run(['python3','/private/tmp/sumo-github-sync.py'],cwd=source,capture_output=True,text=True)
        (backups/'final_github_sync.txt').write_text(result.stdout+result.stderr)
        if result.returncode==0:break
        if attempt==2:raise RuntimeError('GitHub sync failed; local data remains verified')
        time.sleep(5)
    # Allow scheduled shutdown's one-minute grace, then record port reachability.
    checkpoint('verifying_scheduled_shutdown')
    states={}
    for host in ['110.41.43.200','110.41.22.26']:
        for attempt in range(12):
            with socket.socket() as sock:
                sock.settimeout(5);result=sock.connect_ex((host,22))
            if result!=0:states[host]={'ssh_unreachable':True,'connect_result':result};break
            time.sleep(10)
        else:states[host]={'ssh_unreachable':False,'note':'Shutdown command succeeded earlier; SSH still reachable, inspect'}
    (backups/'shutdown_network_checks.json').write_text(json.dumps(states,indent=2)+'\n')
    checkpoint('complete',shutdown_checks=states,github_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=source,text=True).strip(),display_url='https://huayuan.zheming.cloud/twin/')

if __name__=='__main__':main()
