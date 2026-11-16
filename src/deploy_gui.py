#!/usr/bin/env python3
"""Deploy the read-only replay under the existing Huayuan web virtual host."""
import datetime,gzip,hashlib,json,os
from pathlib import Path
import shutil,subprocess,sys,tarfile

def main():
    archive=Path(sys.argv[1]).resolve();base=Path('/opt/huayuan-twin');stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')
    release=base/'releases'/stamp;release.mkdir(parents=True,exist_ok=False)
    with tarfile.open(archive) as tar:tar.extractall(release,filter='data')
    for name in ['index.html','app.css','app.js','data.js']:assert (release/name).is_file(),name
    for asset in release.rglob('*.js'):
        with asset.open('rb') as source,gzip.open(str(asset)+'.gz','wb',compresslevel=6) as target:shutil.copyfileobj(source,target)
    cfg=Path('/opt/sincero/deploy/personal-site.caddy');old=cfg.read_text()
    begin='# BEGIN HUAYUAN TWIN';end='# END HUAYUAN TWIN'
    snippet='''# BEGIN HUAYUAN TWIN
    redir /twin /twin/ 308
    handle_path /twin/* {
        root * /opt/huayuan-twin/current
        header Cache-Control "no-cache"
        file_server {
            precompressed gzip
        }
    }
    # END HUAYUAN TWIN'''
    if begin in old:
        assert old.count(begin)==old.count(end)==1
        start,finish=old.index(begin),old.index(end)+len(end);new=old[:start]+snippet+old[finish:]
    else:
        marker='huayuan.zheming.cloud {';assert old.count(marker)==1
        new=old.replace(marker,marker+'\n    '+snippet,1)
    backup=base/('personal-site-'+stamp+'.caddy.bak');backup.write_text(old)
    current=base/'current';previous=str(current.resolve()) if current.exists() else None
    staging=base/('current-'+stamp);staging.symlink_to(release);os.replace(staging,current)
    cfg.write_text(new)
    if 'DOMAIN' not in os.environ:
        pid=subprocess.check_output(['systemctl','show','caddy','-p','MainPID','--value'],text=True).strip()
        for entry in Path('/proc',pid,'environ').read_bytes().split(b'\0'):
            if entry.startswith(b'DOMAIN='):os.environ['DOMAIN']=entry.partition(b'=')[2].decode()
    try:
        subprocess.run(['caddy','validate','--config','/etc/caddy/Caddyfile','--adapter','caddyfile'],check=True,capture_output=True)
        subprocess.run(['systemctl','reload','caddy'],check=True)
    except BaseException:
        cfg.write_text(old)
        if previous:
            rollback=base/('rollback-'+stamp);rollback.symlink_to(previous);os.replace(rollback,current)
        raise
    report={'url':'https://huayuan.zheming.cloud/twin/','release':str(release),'config_backup':str(backup),
            'data_sha256':hashlib.sha256((release/'data.js').read_bytes()).hexdigest(),'scope':'Synthetic campus replay; see in-page population, dates, sampling and model labels'}
    (release/'deployment.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))

if __name__=='__main__':main()
