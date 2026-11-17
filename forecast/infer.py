"""Inference from the last 24 complete five-minute buckets, without future labels."""
import argparse,json
from datetime import datetime,timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
import torch
from model import JointGRU

def calendar(times):
    seconds=np.array([t.hour*3600+t.minute*60+t.second for t in times])
    weekday=np.array([t.weekday() for t in times])
    phase=seconds/86400
    return np.concatenate([np.sin(2*np.pi*phase)[:,None],np.cos(2*np.pi*phase)[:,None],np.eye(7)[weekday]],1).astype(np.float32)

class Predictor:
    def __init__(self,artifact,device='cpu'):
        artifact=Path(artifact);self.meta=json.loads((artifact/'data_metadata.json').read_text());self.device=device
        with np.load(artifact/'preprocessor.npz',allow_pickle=False) as f:self.stats={k:f[k] for k in f.files}
        checkpoint=torch.load(artifact/'best_gru.pt',map_location=device,weights_only=True)
        self.model=JointGRU(**checkpoint['config']).to(device);self.model.load_state_dict(checkpoint['state_dict']);self.model.eval()
        self.epoch=checkpoint['epoch']
    def inputs(self,window,as_of):
        if as_of.tzinfo is None:raise ValueError('as_of must include a timezone offset')
        as_of=as_of.astimezone(ZoneInfo('Asia/Shanghai'))
        if as_of.minute%5!=4 or as_of.second!=59 or as_of.microsecond:raise ValueError('as_of must end a complete five-minute bucket, e.g. 12:04:59+08:00')
        window=np.asarray(window,dtype=np.float32);points=len(self.meta['points']);history=self.meta['history_bins'];s=self.stats
        if window.shape!=(points,history,4):raise ValueError(f'Expected ({points},{history},4) in metadata point order: arrivals, departures, passes, occupancy')
        if not np.isfinite(window).all() or (window<0).any():raise ValueError('Counts must be finite and nonnegative; missing observations need an explicit upstream policy')
        nearby=(window[s['neighbors']]*s['weights'][:,:,None,None]).sum(1).astype(np.float32)
        glob=np.broadcast_to(window.mean(0,keepdims=True),window.shape)
        derived=np.concatenate([window,nearby,glob],-1)
        normalized=((derived-s['mean'][:,None,:])/s['std'][:,None,:]).astype(np.float32)
        times=[as_of-timedelta(minutes=5*(history-1-i)) for i in range(history)]
        cal=np.broadcast_to(calendar(times)[None,:,:],(points,history,9))
        x=np.concatenate([normalized,cal],-1);active=s['active']
        horizons=self.meta['horizon_minutes'];future=np.tile(calendar([as_of+timedelta(minutes=h) for h in horizons]).reshape(1,-1),(len(active),1))
        def slot(t):return t.weekday()*288+(t.hour*60+t.minute)//5
        occ=np.stack([s['seasonal'][slot(as_of+timedelta(minutes=h)),active,3] for h in horizons],1)
        flow=np.stack([sum(s['seasonal'][slot(as_of+timedelta(minutes=5*j)),active,2] for j in range(1,h//5+1)) for h in horizons],1)
        base=np.where(s['kind'][active,None]==0,occ,flow).astype(np.float32)
        values=[x[active],active,s['kind'][active],future,base,s['scales'][active]]
        return [torch.from_numpy(np.asarray(v)).to(self.device) for v in values]
    @torch.inference_mode()
    def predict(self,window,as_of):
        x,ids,kind,future,base,scale=self.inputs(window,as_of);pred=self.model(x,ids,kind,future,base,scale).cpu().numpy();by_id={int(p):i for i,p in enumerate(self.stats['active'])}
        points=[]
        for p,info in enumerate(self.meta['points']):
            row={'point_id':info['id'],'label':info['label'],'target':'cumulative_passes' if self.stats['kind'][p] else 'occupancy','status':'ok' if p in by_id else 'insufficient_training_samples'}
            if p in by_id:row['predictions']={str(h):round(float(pred[by_id[p],i]),2) for i,h in enumerate(self.meta['horizon_minutes'])}
            points.append(row)
        return {'as_of':as_of.isoformat(),'horizon_minutes':self.meta['horizon_minutes'],'synthetic_training_data':True,'real_world_accuracy_validated':False,'selected_epoch':self.epoch,'points':points}

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('artifact',type=Path);ap.add_argument('window',type=Path,help='npz containing window, in saved metadata point order');ap.add_argument('--as-of',required=True);ap.add_argument('--device',default='cpu');ap.add_argument('--output',type=Path);a=ap.parse_args()
    result=Predictor(a.artifact,a.device).predict(np.load(a.window,allow_pickle=False)['window'],datetime.fromisoformat(a.as_of));encoded=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    if a.output:a.output.write_text(encoded)
    else:print(encoded,end='')
