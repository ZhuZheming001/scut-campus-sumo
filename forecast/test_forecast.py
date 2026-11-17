import json,tempfile,unittest
from pathlib import Path
import numpy as np
import torch
from datetime import datetime,timedelta
from data import Series
from model import JointGRU,balanced_loss
from infer import Predictor

class ForecastTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.raw=np.zeros((2,3,4032,4),dtype=np.float32);self.raw[:,0,:,3]=np.arange(4032);self.raw[:,1,:,2]=2
        self.meta={'start_date':'2026-11-16','source_sha256':['test-a','test-b'],'points':[{'id':str(i),'label':str(i),'xy':[i*100,0],'category':'intersection' if i==1 else 'building'} for i in range(3)]}
        (self.root/'metadata.json').write_text(json.dumps(self.meta));self.save()
    def save(self):np.savez_compressed(self.root/'raw.npz',raw=self.raw)
    def tearDown(self):self.tmp.cleanup()
    def test_snapshot_and_cumulative_targets_are_distinct(self):
        s=Series(self.root);t=np.array([100,100]);p=np.array([0,1])
        np.testing.assert_array_equal(s.target(0,t,p),[[101,103,106],[2,6,12]])
    def test_windows_never_use_future_split_labels(self):
        s=Series(self.root);train=s.origins(0,10);val=s.origins(10,12)
        self.assertLess(train[-1]+6,2880);self.assertGreaterEqual(val[0],2880);self.assertLess(val[-1]+6,3456)
    def test_holdout_data_cannot_change_training_statistics(self):
        s=Series(self.root);self.raw[1]+=100000;self.raw[0,:,2880:]+=50000;self.save();changed=Series(self.root)
        for name in ['mean','std','scales','seasonal','active']:np.testing.assert_array_equal(getattr(s,name),getattr(changed,name))
    def test_heads_and_flow_conservation(self):
        torch.manual_seed(9);model=JointGRU(3,21,hidden=8,layers=1,embedding=4)
        x=torch.zeros(2,24,21);point=torch.tensor([0,1]);kind=torch.tensor([0,1]);future=torch.zeros(2,27);base=torch.tensor([[700.,650.,600.],[2.,6.,12.]]);scale=torch.ones(2,3)
        pred=model(x,point,kind,future,base,scale);torch.testing.assert_close(pred,base)
        self.assertTrue((pred[1,1:]>=pred[1,:-1]).all());self.assertTrue((pred>=0).all())
        loss=balanced_loss(pred,pred+1,scale,kind);loss.backward();self.assertTrue(torch.isfinite(loss))
    def test_standalone_inference_uses_frozen_training_preprocessing(self):
        s=Series(self.root);s.export_preprocessor(self.root);config=dict(points=3,features=21,hidden=8,layers=1,embedding=4)
        model=JointGRU(**config);torch.save({'state_dict':model.state_dict(),'config':config,'epoch':1},self.root/'best_gru.pt')
        predictor=Predictor(self.root);t=3400;as_of=datetime.fromisoformat(self.meta['start_date']+'T00:00:00+08:00')+timedelta(seconds=t*300+299)
        frozen=predictor.inputs(s.raw[1,:,t-23:t+1],as_of);batch=s.batch(1,np.repeat(t,len(s.active)),s.active,'cpu')
        for actual,expected in zip(frozen,[*batch[:5],batch[6]]):torch.testing.assert_close(actual,expected)
        result=predictor.predict(s.raw[1,:,t-23:t+1],as_of)
        self.assertEqual(result['points'][2]['status'],'insufficient_training_samples')

if __name__=='__main__':unittest.main()
