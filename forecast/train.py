"""One GRU fit on all training windows; validation selection, untouched tests."""
import argparse,csv,datetime,json,os,random,time
from pathlib import Path
import numpy as np
import torch
from data import Series,HORIZONS
from model import JointGRU,balanced_loss

def metrics(pred,true,p,t,s):
    output={};scores=[];minute=(t%288)*5+4.983333;daytime=(minute>=390)&(minute<1380)
    for k,name in [(0,'venue_occupancy'),(1,'intersection_flow')]:
        output[name]={}
        for daytime_only,label in [(False,'all_hours'),(True,'06_30_to_23_00')]:
            mask=(s.kind[p]==k)&(daytime if daytime_only else True);result={}
            for h,H in enumerate(HORIZONS*5):
                error=pred[mask,h]-true[mask,h];den=true[mask,h].sum();normal=np.abs(error)/s.scales[p[mask],h]
                result[str(H)]={'mae':float(np.abs(error).mean()),'rmse':float(np.sqrt((error**2).mean())),'wape':float(np.abs(error).sum()/den) if den else None,'normalized_mae':float(normal.mean()),'samples':int(mask.sum())}
                if daytime_only:scores.append(float(normal.mean()))
            output[name][label]=result
    output['selection_score']=float(np.mean(scores));return output

@torch.inference_mode()
def predict(model,s,rep,t,p,device,batch):
    model.eval();out=[]
    for begin in range(0,len(t),batch):
        x,ids,k,f,b,y,scale=s.batch(rep,t[begin:begin+batch],p[begin:begin+batch],device);out.append(model(x,ids,k,f,b,scale).cpu().numpy())
    return np.concatenate(out)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('data',type=Path);ap.add_argument('output',type=Path);ap.add_argument('--device',default='cuda');ap.add_argument('--epochs',type=int,default=40);ap.add_argument('--patience',type=int,default=6);ap.add_argument('--batch-size',type=int,default=1024);ap.add_argument('--hidden',type=int,default=64);ap.add_argument('--layers',type=int,default=2);ap.add_argument('--history',type=int,default=24);ap.add_argument('--seed',type=int,default=20261117);a=ap.parse_args();a.output.mkdir(parents=True,exist_ok=False)
    if a.device=='cuda' and not torch.cuda.is_available():raise RuntimeError('CUDA unavailable; refusing silent CPU training on paid GPU instance')
    torch.set_num_threads(4);random.seed(a.seed);np.random.seed(a.seed);torch.manual_seed(a.seed)
    if a.device=='cuda':torch.cuda.manual_seed_all(a.seed);torch.backends.cudnn.benchmark=False
    s=Series(a.data,a.history);s.export_preprocessor(a.output);config={'points':s.P,'features':s.feature_count,'hidden':a.hidden,'layers':a.layers,'embedding':16,'horizon_minutes':(HORIZONS*5).tolist()};model=JointGRU(**config).to(a.device)
    train_t,train_p=s.pairs(s.origins(0,10));val_t,val_p=s.pairs(s.origins(10,12));val_y=s.target(0,val_t,val_p)
    optimizer=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.0001);scheduler=torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer,mode='min',factor=.5,patience=2,min_lr=.00001)
    provenance={**s.provenance(),'architecture':'seasonal_residual_joint_GRU','model_config':config,'parameters':sum(p.numel() for p in model.parameters()),'torch_version':torch.__version__,'device':torch.cuda.get_device_name(0) if a.device=='cuda' else a.device,'train_samples_per_epoch':len(train_t),'epochs_max':a.epochs,'early_stop_patience':a.patience,'all_training_windows_used':True}
    (a.output/'provenance.json').write_text(json.dumps(provenance,ensure_ascii=False,indent=2)+'\n');print(json.dumps(provenance,ensure_ascii=False),flush=True)
    reference={name:metrics(s.baseline(name,0,val_t,val_p),val_y,val_p,val_t,s) for name in ['persistence','seasonal_mean','weekly_lag']}
    (a.output/'validation_baselines.json').write_text(json.dumps(reference,indent=2)+'\n')
    best=float('inf');stale=0;history=[];started=time.monotonic();rng=np.random.default_rng(a.seed)
    for epoch in range(1,a.epochs+1):
        epoch_start=time.monotonic();model.train();order=rng.permutation(len(train_t));losses=[]
        for begin in range(0,len(order),a.batch_size):
            idx=order[begin:begin+a.batch_size];x,ids,k,f,b,y,scale=s.batch(0,train_t[idx],train_p[idx],a.device)
            optimizer.zero_grad(set_to_none=True);pred=model(x,ids,k,f,b,scale);loss=balanced_loss(pred,y,scale,k)
            if not torch.isfinite(loss):raise RuntimeError('Nonfinite training loss')
            loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1);optimizer.step();losses.append(float(loss.detach()))
        val_pred=predict(model,s,0,val_t,val_p,a.device,a.batch_size);val=metrics(val_pred,val_y,val_p,val_t,s);score=val['selection_score'];scheduler.step(score)
        row={'epoch':epoch,'training_loss':float(np.mean(losses)),'validation_score':score,'seconds':round(time.monotonic()-epoch_start,2),'learning_rate':optimizer.param_groups[0]['lr']};history.append(row);print(json.dumps(row),flush=True)
        (a.output/'history.json').write_text(json.dumps(history,indent=2)+'\n')
        if score<best-1e-6:
            best=score;stale=0;torch.save({'state_dict':{k:v.detach().cpu() for k,v in model.state_dict().items()},'config':config,'epoch':epoch,'validation_score':score},a.output/'best_gru.pt');(a.output/'best_validation.json').write_text(json.dumps(val,indent=2)+'\n')
        else:stale+=1
        if stale>=a.patience:break
    checkpoint=torch.load(a.output/'best_gru.pt',map_location=a.device,weights_only=True);model.load_state_dict(checkpoint['state_dict']);results={}
    for rep,start,end,name in [(0,12,14,'A_test_days13_14'),(1,7,14,'B_independent_days8_14')]:
        t,p=s.pairs(s.origins(start,end));truth=s.target(rep,t,p);pred=predict(model,s,rep,t,p,a.device,a.batch_size)
        result={key:metrics(s.baseline(key,rep,t,p),truth,p,t,s) for key in ['persistence','seasonal_mean','weekly_lag']};result['GRU']=metrics(pred,truth,p,t,s);results[name]=result
        # Dense predictions are preserved for every active point and horizon.
        import gzip
        with gzip.open(a.output/(name+'_predictions.csv.gz'),'wt',encoding='utf-8-sig',newline='') as f:
            writer=csv.writer(f);writer.writerow(['point_id','label','target','origin_bin','horizon_minutes','actual','gru','seasonal_mean','persistence','weekly_lag'])
            baselines={key:s.baseline(key,rep,t,p) for key in ['seasonal_mean','persistence','weekly_lag']}
            for i in range(len(t)):
                point=s.points[p[i]]
                for h,H in enumerate(HORIZONS*5):writer.writerow([point['id'],point['label'],'occupancy' if s.kind[p[i]]==0 else 'cumulative_passes',int(t[i]),int(H),float(truth[i,h]),round(float(pred[i,h]),4),*[round(float(baselines[k][i,h]),4) for k in ['seasonal_mean','persistence','weekly_lag']]])
        print('Test completed',name,flush=True)
    report={'selected_epoch':checkpoint['epoch'],'epochs_run':len(history),'wall_seconds':round(time.monotonic()-started,2),'validation_selection':'daytime normalized MAE, tasks and horizons equally weighted','results':results,'synthetic_data_only':True,'real_world_accuracy_validated':False}
    (a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n');(a.output/'complete').write_text(datetime.datetime.now(datetime.timezone.utc).isoformat()+'\n');print(json.dumps(report),flush=True)

if __name__=='__main__':main()
