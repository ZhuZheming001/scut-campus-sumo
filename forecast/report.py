"""Render an offline, auditable comparison after the held-out evaluation is done."""
import argparse,csv,gzip,json
from pathlib import Path
import numpy as np

METHODS=['GRU','seasonal_mean','weekly_lag','persistence']
TITLES={'GRU':'GRU','seasonal_mean':'Training weekday mean','weekly_lag':'Previous week','persistence':'Persistence'}

def render(run,destination):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for font in ['PingFang SC','Heiti TC','Noto Sans CJK SC']:
        if any(f.name==font for f in font_manager.fontManager.ttflist):plt.rcParams['font.family']=font;break
    plt.rcParams['axes.unicode_minus']=False
    run=Path(run);destination=Path(destination);destination.mkdir(parents=True,exist_ok=True)
    report=json.loads((run/'report.json').read_text());provenance=json.loads((run/'provenance.json').read_text())
    tables=['# GRU v0.1 留出测试','',f"单向两层，隐藏单元 {provenance['model_config']['hidden']}，选择第 {report['selected_epoch']} 轮，共训练 {report['epochs_run']} 轮。训练及最终评估用时 {report['wall_seconds']/60:.1f} 分钟。",'', '以下只证明仿真数据上的结果，尚未验证真实校园准确率。日间口径为预测起点 06:30–23:00；单位为人数／通过人次。','']
    tests=list(report['results']);tasks=['venue_occupancy','intersection_flow']
    fig,axes=plt.subplots(2,2,figsize=(13,8),constrained_layout=True)
    for col,test in enumerate(tests):
        tables.extend([f'## {test}','','| 目标 | 跨度 | GRU MAE | 历史均值 MAE | 上周同期 MAE | 持续基线 MAE | GRU 相对最好基线的 MAE 降幅 |','| --- | --- | --- | --- | --- | --- | --- |'])
        for row,task in enumerate(tasks):
            label='在场人数' if row==0 else '累计通过人次';ax=axes[row,col]
            for h in ['5','15','30']:
                values=[report['results'][test][method][task]['06_30_to_23_00'][h]['mae'] for method in METHODS]
                best=min(values[1:]);improvement=(1-values[0]/best)*100 if best else None
                rate=f'{improvement:+.1f}%' if improvement is not None else '—'
                tables.append('| '+label+' | '+h+' 分钟 | '+' | '.join(f'{v:.3f}' for v in values)+' | '+rate+' |')
            for j,method in enumerate(METHODS[:3]):
                values=[report['results'][test][method][task]['06_30_to_23_00'][h]['mae'] for h in ['5','15','30']]
                ax.bar(np.arange(3)+(j-1)*.24,values,.24,label=TITLES[method])
            ax.set_xticks(range(3),['5 min','15 min','30 min']);ax.set_ylabel('MAE: '+('people' if row==0 else 'passes'));ax.set_title(('A temporal test' if col==0 else 'B independent seed')+' / '+('occupancy' if row==0 else 'cumulative flow'));ax.grid(axis='y',alpha=.2)
            if row==0 and col==0:ax.legend(fontsize=8)
        tables.append('')
    fig.suptitle('Synthetic campus data · daytime held-out errors',fontsize=15);fig.savefig(destination/'heldout_mae.png',dpi=150);plt.close(fig)
    history=json.loads((run/'history.json').read_text());fig,axes=plt.subplots(1,2,figsize=(11,3.6),constrained_layout=True)
    for ax,key,title in zip(axes,['training_loss','validation_score'],['Training balanced Smooth L1','Validation normalized MAE']):
        ax.plot([r['epoch'] for r in history],[r[key] for r in history],marker='o',markersize=3);ax.axvline(report['selected_epoch'],color='#d69b21',linestyle='--',label='Selected epoch');ax.set_xlabel('Epoch');ax.set_title(title);ax.grid(alpha=.2)
    axes[1].legend();fig.savefig(destination/'training_history.png',dpi=150);plt.close(fig)
    meta=json.loads((run/'data_metadata.json').read_text());points=meta['points']
    with np.load(run/'preprocessor.npz',allow_pickle=False) as stats:
        rank=np.argsort(np.where(stats['kind']==1,stats['seasonal'][:,:,2].sum(0),-1))[::-1]
    selected=['B026','B031','B032','B033']+[points[int(i)]['id'] for i in rank[:2]]
    traces={p:[] for p in selected};filename=run/'B_independent_days8_14_predictions.csv.gz'
    with gzip.open(filename,'rt',encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            if r['point_id'] in traces and int(r['horizon_minutes'])==15 and int(r['origin_bin'])//288==8:traces[r['point_id']].append(r)
    fig,axes=plt.subplots(3,2,figsize=(14,10),constrained_layout=True)
    for ax,p in zip(axes.flat,selected):
        rows=traces[p]
        if not rows:ax.set_visible(False);continue
        time=np.array([int(r['origin_bin'])%288*5/60 for r in rows])
        for field,name,color in [('actual','Actual future target','#222f43'),('gru','GRU','#2673d9'),('seasonal_mean','Training weekday mean','#dc9d31')]:ax.plot(time,[float(r[field]) for r in rows],label=name,color=color,linewidth=1.2,alpha=.9)
        ax.set_title(rows[0]['label']+' / '+('occupancy at t+15 min' if rows[0]['target']=='occupancy' else 'passes over next 15 min'));ax.set_xlabel('Forecast origin (local hour)');ax.set_xlim(6,23);ax.set_xticks([6,9,12,15,18,21,23]);ax.grid(alpha=.2)
    axes.flat[0].legend(fontsize=8);fig.suptitle('B day 9 · 15-minute forecasts · synthetic data',fontsize=15);fig.savefig(destination/'point_traces.png',dpi=150);plt.close(fig)
    (destination/'results.md').write_text('\n'.join(tables)+'\n')
    print('Rendered reports to',destination)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('run',type=Path);ap.add_argument('destination',type=Path);a=ap.parse_args();render(a.run,a.destination)
