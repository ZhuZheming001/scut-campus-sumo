"""Exercise backup guards without contacting a server or shutting anything down."""
import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import backup_campaign

class BackupGuards(unittest.TestCase):
    def test_shutdown_happens_only_after_all_local_archives_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp);rep=dest/'rep01';rep.mkdir();items=[];body=b'verified synthetic artifact'
            for day in range(1,15):
                name=f'day_{day:02d}.tar.gz';(rep/name).write_bytes(body)
                items.append({'day':day,'archive':name,'archive_sha256':hashlib.sha256(body).hexdigest(),'archive_bytes':len(body),'activity_plan_sha256':str(day)})
            def remote(host,socket,code):
                if 'shutdown' in code:
                    receipt=json.loads((rep/'backup_receipt.json').read_text());self.assertEqual(receipt['verified_days'],14)
                    return 'shutdown scheduled after verified local backup'
                if 'campaign_manifest.json' in code:return json.dumps({'all_passed':True,'unique_daily_plans':14})
                return json.dumps({'status':{'state':'complete','completed_days':14},'artifacts':items})
            with patch.object(backup_campaign,'ssh',side_effect=remote),patch('builtins.print'):
                result=backup_campaign.watch(('example.invalid','unused',1),dest)
            self.assertTrue(result['all_archive_sha256_verified'])

    def test_corrupt_download_never_reaches_shutdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            item={'day':1,'archive':'day_01.tar.gz','archive_sha256':hashlib.sha256(b'valid').hexdigest(),'archive_bytes':5,'activity_plan_sha256':'one'};calls=[]
            def remote(host,socket,code):
                calls.append(code);return json.dumps({'status':{'state':'running'},'artifacts':[item]})
            def corrupt(command,**kwargs):Path(command[-1]).write_bytes(b'wrong')
            with patch.dict(backup_campaign.KNOWN_HOSTS,{'example.invalid':'unused'}),patch.object(backup_campaign,'ssh',side_effect=remote),patch.object(backup_campaign.subprocess,'run',side_effect=corrupt),self.assertRaises(AssertionError):
                backup_campaign.watch(('example.invalid','unused',1),Path(tmp))
            self.assertFalse(any('shutdown' in c for c in calls))
if __name__=='__main__':unittest.main()
