#!/usr/bin/env python3
"""Download/checksum daily artifacts. Power off only after all 14 verify locally.
Run this on the user's Mac; no passwords or API keys are stored here.
"""
import argparse,concurrent.futures,hashlib,json,os,subprocess,time
from pathlib import Path
KNOWN_HOSTS={'110.41.43.200':'/private/tmp/huayuan-twin-known-hosts','110.41.22.26':'/private/tmp/huayuan-twin-study2-known-hosts'}
SERVERS=[('110.41.43.200','/private/tmp/huayuan-twin-study-recovered-ssh',1),('110.41.22.26','/private/tmp/huayuan-twin-study2-recovered-ssh',2)]
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def ssh(host,socket,code):
    r=subprocess.run(['ssh','-S',socket,'-o','BatchMode=yes','-o','UserKnownHostsFile='+KNOWN_HOSTS[host],'-o','ConnectTimeout=15','root@'+host,'python3 -B -'],input=code,text=True,capture_output=True,timeout=45)
    if r.returncode:raise RuntimeError(host+': '+r.stderr[-500:])
    return r.stdout

def watch(server,destination):
    host,socket,rep=server;remote=f'/root/scut_sumo/studies/production_14d_v02_rep{rep:02d}';local=destination/f'rep{rep:02d}';local.mkdir(parents=True,exist_ok=True);verified={}
    last_state=None
    while len(verified)<14:
        raw=ssh(host,socket,f"from pathlib import Path\nimport json\np=Path({remote!r}); print(json.dumps({{'status':json.loads((p/'campaign_status.json').read_text()) if (p/'campaign_status.json').exists() else {{}},'artifacts':[json.loads(f.read_text()) for f in sorted((p/'artifacts').glob('day_*.json'))]}}))")
        data=json.loads(raw);state=data['status']
        for m in data['artifacts']:
            day=m['day']
            if day in verified:continue
            target=local/m['archive'];partial=target.with_suffix('.partial')
            if not target.exists() or sha(target)!=m['archive_sha256']:
                subprocess.run(['scp','-o','ControlPath='+socket,'-o','BatchMode=yes','-o','UserKnownHostsFile='+KNOWN_HOSTS[host],'-o','ConnectTimeout=15','root@'+host+':'+remote+'/artifacts/'+m['archive'],str(partial)],check=True,timeout=900)
                assert partial.stat().st_size==m['archive_bytes'] and sha(partial)==m['archive_sha256'],'Backup checksum mismatch'
                os.replace(partial,target)
            verified[day]=m;(local/f'day_{day:02d}.json').write_text(json.dumps(m,indent=2)+'\n')
            (local/'backup_progress.json').write_text(json.dumps({'verified_days':sorted(verified),'downloaded_bytes':sum(x['archive_bytes'] for x in verified.values()),'host':host})+'\n')
            print(json.dumps({'replicate':rep,'backed_up_day':day,'bytes':m['archive_bytes']}),flush=True)
        if state.get('state')=='failed':raise RuntimeError(host+' campaign failed: '+json.dumps(state))
        key=(state.get('state'),state.get('completed_days'))
        if key!=last_state:print(json.dumps({'replicate':rep,'status':state}),flush=True);last_state=key
        if len(verified)<14:time.sleep(20)
    assert len({x['activity_plan_sha256'] for x in verified.values()})==14
    # Ensure final campaign completion was persisted before authorizing shutdown.
    confirmation=ssh(host,socket,f"from pathlib import Path\nimport json\np=Path({remote!r});m=json.loads((p/'campaign_manifest.json').read_text());assert m['all_passed'] and m['unique_daily_plans']==14;print(json.dumps(m))")
    (local/'campaign_manifest.json').write_text(confirmation)
    receipt={'host':host,'verified_days':14,'all_archive_sha256_verified':True,'shutdown_authorized_by_user':True};(local/'backup_receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    # Shutdown is deliberately downstream of successful local checksums.
    result=ssh(host,socket,"import subprocess\nsubprocess.run(['shutdown','-h','+1'],check=True);print('shutdown scheduled after verified local backup')")
    (local/'shutdown_receipt.txt').write_text(result);print(host+': '+result.strip(),flush=True)
    return receipt

def main():
    ap=argparse.ArgumentParser();ap.add_argument('destination',type=Path);args=ap.parse_args();args.destination.mkdir(parents=True,exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        fs=[pool.submit(watch,s,args.destination) for s in SERVERS]
        for future in concurrent.futures.as_completed(fs):print(json.dumps(future.result()),flush=True)

if __name__=='__main__':main()
