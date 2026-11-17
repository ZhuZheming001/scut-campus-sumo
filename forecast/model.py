"""Shared temporal encoder with distinct occupancy and cumulative-flow heads."""
import torch
from torch import nn

class JointGRU(nn.Module):
    def __init__(self,points,features,hidden=64,layers=2,embedding=16,horizon_minutes=(5,15,30)):
        super().__init__();self.embedding=nn.Embedding(points,embedding)
        self.encoder=nn.GRU(features+embedding,hidden,num_layers=layers,batch_first=True,dropout=.1 if layers>1 else 0)
        count=len(horizon_minutes)
        def head():return nn.Sequential(nn.Linear(hidden+embedding+9*count,64),nn.SiLU(),nn.Linear(64,count))
        self.occupancy=head();self.flow=head()
        for h in [self.occupancy,self.flow]:nn.init.zeros_(h[-1].weight);nn.init.zeros_(h[-1].bias)
    def forward(self,x,point,kind,future,base,scale):
        e=self.embedding(point);sequence=torch.cat([x,e[:,None,:].expand(-1,x.shape[1],-1)],dim=-1)
        encoded,_=self.encoder(sequence);context=torch.cat([encoded[:,-1],e,future],dim=-1)
        delta_occ=self.occupancy(context);delta_flow=self.flow(context)
        occ=(base+delta_occ*scale).clamp_min(0)
        # Predict disjoint nonnegative segments, guaranteeing 30>=15>=5.
        segments=torch.cat([base[:,0:1],base[:,1:]-base[:,:-1]],dim=1)
        segments=(segments+delta_flow*scale).clamp_min(0);flow=segments.cumsum(1)
        return torch.where(kind[:,None]==0,occ,flow)

def balanced_loss(pred,target,scale,kind):
    losses=nn.functional.smooth_l1_loss(pred/scale,target/scale,reduction='none').mean(1)
    groups=[losses[kind==k].mean() for k in [0,1] if (kind==k).any()]
    return torch.stack(groups).mean()
