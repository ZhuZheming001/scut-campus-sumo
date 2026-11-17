"""Full-population data, chronological splits and train-only normalizers."""
import csv,gzip,hashlib,json
from datetime import date
from pathlib import Path
import numpy as np
HORIZONS=np.array([1,3,6],dtype=np.int64)
FIELDS=['arrivals','departures','passes','occupancy_at_bin_end']

def prepare(root,destination):
    root=Path(root);destination=Path(destination);destination.mkdir(parents=True,exist_ok=True)
    points=json.loads((root/'output/campus_registry.json').read_text())['points'];ids={p['id']:i for i,p in enumerate(points)}
    raw=np.zeros((2,len(points),4032,4),dtype=np.float32);seen=np.zeros(raw.shape[:3],dtype=bool);hashes=[];dates=None
    for rep in range(2):
        path=root/'results/18700-14d'/f'rep{rep+1:02d}/training_points_5min_all14days.csv.gz';hashes.append(hashlib.sha256(path.read_bytes()).hexdigest())
        with gzip.open(path,'rt',encoding='utf-8-sig',newline='') as f:
            rows=csv.DictReader(f)
            for r in rows:
                if dates is None:dates=date.fromisoformat(r['date'])
                t=(date.fromisoformat(r['date'])-dates).days*288+int(r['minute_of_day'])//5;p=ids[r['point_id']]
                assert 0<=t<4032 and not seen[rep,p,t]
                raw[rep,p,t]=[float(r[k]) for k in FIELDS];seen[rep,p,t]=True
    assert seen.all() and np.isfinite(raw).all() and (raw>=0).all()
    meta={'start_date':dates.isoformat(),'points':[{k:p[k] for k in ['id','label','category','xy','lat','lon']} for p in points],'source_sha256':hashes,'shape':list(raw.shape),'fields':FIELDS,'synthetic':True}
    np.savez_compressed(destination/'raw.npz',raw=raw);(destination/'metadata.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'prepared_shape':raw.shape,'directory':str(destination)},ensure_ascii=False),flush=True)

class Series:
    def __init__(self,directory,history=24,train_days=10):
        directory=Path(directory);self.meta=json.loads((directory/'metadata.json').read_text());self.raw=np.load(directory/'raw.npz',allow_pickle=False)['raw'];self.points=self.meta['points'];self.history=history
        self.R,self.P,self.T,_=self.raw.shape;self.end=train_days*288;self.kind=np.array([int(p['category']=='intersection') for p in self.points])
        train=self.raw[0,:,:self.end];self.active=np.flatnonzero(np.where(self.kind==0,train[:,:,3].max(1)>0,train[:,:,2].max(1)>0))
        self.prefix=np.concatenate([np.zeros((self.R,self.P,1)),np.cumsum(self.raw[:,:,:,2],axis=2,dtype=np.float64)],axis=2)
        occ_std=np.maximum(train[:,:,3].std(1),1);flow_std=[]
        pref=self.prefix[0,:,:self.end+1]
        for h in HORIZONS:flow_std.append(np.maximum((pref[:,h:]-pref[:,:-h]).std(1),1))
        self.scales=np.where(self.kind[:,None]==0,occ_std[:,None],np.stack(flow_std,axis=1)).astype(np.float32)
        xy=np.array([p['xy'] for p in self.points]);dist=np.sqrt(((xy[:,None]-xy[None,:])**2).sum(2));np.fill_diagonal(dist,np.inf)
        neighbors=np.argsort(dist,axis=1)[:,:6];weights=1/(np.take_along_axis(dist,neighbors,1)+30);weights/=weights.sum(1,keepdims=True)
        self.neighbors=neighbors;self.weights=weights
        nearby=(self.raw[:,neighbors,:,:]*weights[None,:,:,None,None]).sum(2).astype(np.float32)
        glob=np.broadcast_to(self.raw.mean(1,keepdims=True),self.raw.shape)
        derived=np.concatenate([self.raw,nearby,glob],axis=-1);mean=derived[0,:,:self.end].mean(1);std=np.maximum(derived[0,:,:self.end].std(1),1)
        self.features=((derived-mean[None,:,None,:])/std[None,:,None,:]).astype(np.float32);self.mean=mean;self.std=std
        indices=np.arange(self.T+7);clock=((indices%288)*300+299)/86400;weekday=(date.fromisoformat(self.meta['start_date']).weekday()+indices//288)%7
        self.calendar=np.concatenate([np.sin(2*np.pi*clock)[:,None],np.cos(2*np.pi*clock)[:,None],np.eye(7)[weekday]],axis=1).astype(np.float32)
        self.week_slot=weekday*288+indices%288
        seasonal=np.zeros((2016,self.P,4),dtype=np.float64);counts=np.zeros(2016)
        for t in range(self.end):seasonal[self.week_slot[t]]+=self.raw[0,:,t];counts[self.week_slot[t]]+=1
        assert (counts>0).all();self.seasonal=(seasonal/counts[:,None,None]).astype(np.float32)
        self.feature_count=self.features.shape[-1]+self.calendar.shape[-1]
    def origins(self,start_day,end_day):return np.arange(max(self.history-1,start_day*288),end_day*288-int(HORIZONS.max()),dtype=np.int64)
    def pairs(self,origins):return np.repeat(origins,len(self.active)),np.tile(self.active,len(origins))
    def target(self,rep,t,p):
        occ=self.raw[rep,p[:,None],t[:,None]+HORIZONS[None,:],3]
        flow=self.prefix[rep,p[:,None],t[:,None]+1+HORIZONS]-self.prefix[rep,p,t+1][:,None]
        return np.where(self.kind[p,None]==0,occ,flow).astype(np.float32)
    def baseline(self,which,rep,t,p):
        if which=='persistence':return np.where(self.kind[p,None]==0,self.raw[rep,p,t,3,None],self.raw[rep,p,t,2,None]*HORIZONS).astype(np.float32)
        if which=='weekly_lag':
            assert (t>=2016).all();return self.target(rep,t-2016,p)
        occ=np.stack([self.seasonal[self.week_slot[t+h],p,3] for h in HORIZONS],1)
        flow=np.stack([sum(self.seasonal[self.week_slot[t+j],p,2] for j in range(1,int(h)+1)) for h in HORIZONS],1)
        return np.where(self.kind[p,None]==0,occ,flow).astype(np.float32)
    def batch(self,rep,t,p,device):
        import torch
        steps=t[:,None]+np.arange(-self.history+1,1)[None,:]
        x=np.concatenate([self.features[rep,p[:,None],steps],self.calendar[steps]],axis=-1)
        future=self.calendar[t[:,None]+HORIZONS].reshape(len(t),-1)
        values=[x,p,self.kind[p],future,self.baseline('seasonal_mean',rep,t,p),self.target(rep,t,p),self.scales[p]]
        return [torch.from_numpy(np.asarray(v)).to(device) for v in values]
    def provenance(self):
        return {'train':'A days1–10','validation':'A days11–12','test':'A days13–14','independent_seed_test':'B days8–14','history_bins':self.history,'bin_minutes':5,'horizon_minutes':(HORIZONS*5).tolist(),'targets':{'venue':'occupancy_at_bin_end(t+h)','intersection':'sum(passes over next h minutes)'},'normalization_fit':'A first10 days only','active_training_points':len(self.active),'occupancy_points':int((self.kind[self.active]==0).sum()),'flow_points':int((self.kind[self.active]==1).sum()),'inactive_point_ids':[p['id'] for i,p in enumerate(self.points) if i not in set(self.active)],'source_sha256':self.meta['source_sha256'],'synthetic':True}
    def export_preprocessor(self,directory):
        directory=Path(directory)
        np.savez_compressed(directory/'preprocessor.npz',mean=self.mean,std=self.std,scales=self.scales,seasonal=self.seasonal,neighbors=self.neighbors,weights=self.weights,kind=self.kind,active=self.active)
        (directory/'data_metadata.json').write_text(json.dumps({**self.meta,'history_bins':self.history,'horizon_minutes':(HORIZONS*5).tolist()},ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('root');ap.add_argument('destination');a=ap.parse_args();prepare(a.root,a.destination)
