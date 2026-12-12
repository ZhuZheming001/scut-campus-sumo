from pathlib import Path
import json,base64,csv
folder=Path(__file__).resolve().parents[1]
def read(path):
 with path.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
data={}
for j in (1,2):
 d=folder/f'rep0{j}';group={}
 for m in read(d/'metrics.csv')+read(d/'robustness.csv'):
  q=m['scenario']+m['share_pct']
  if m.get('adjust_m'):q+='%+dm'%int(m['adjust_m'])
  m['flow']=read(d/q/'flow.csv')
  group[q]=m
 data[str(j)]=group
imgs={k:'data:image/png;base64,'+base64.b64encode((folder/'maps'/('location' if k=='A' else k+'.tmp').replace('.tmp','')).with_suffix('.png').read_bytes()).decode() for k in 'ABCD'}
s="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>天桥午餐人流 · 对照读数</title><style>
*{box-sizing:border-box}body{margin:0 auto;max-width:1540px;color:#192f38;background:#f6f5ef;font:17px/1.6 'PingFang SC','Microsoft YaHei',sans-serif;padding:3vw 4vw}h1{font-size:clamp(26px,3.3vw,50px);line-height:1.2;margin:0 0 20px}p{color:#456169;margin:12px 0}button,select{color:inherit;background:transparent;font:inherit;padding:.35em .55em;border:1px solid #95a5a2;cursor:pointer}nav{display:flex;flex-wrap:wrap;gap:15px;align-items:center;margin:26px 0}select{margin-left:7px}label{white-space:nowrap}button[aria-pressed=true]{color:white;background:#20576b;border-color:#20576b}main{display:grid;grid-template-columns:1.15fr 1fr;gap:3%;align-items:center}img{width:100%;vertical-align:middle}h2{font-size:25px;margin:.7em 0}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}td,th{padding:9px 7px;text-align:right;border-bottom:1px solid #c6ceca}td:first-child,th:first-child{text-align:left}th{color:#47636a;font-weight:500}td:last-child{color:#b13c20;font-weight:650}input{display:block;accent-color:#b13c20;width:100%;margin:22px 0 5px}footer{font-size:15px;color:#50646a;margin-top:36px;border-top:1px solid #c7cfcd;padding-top:18px}strong{color:#bf3e22}.cap{font-size:15px}#options{display:flex;gap:8px;flex-wrap:wrap}#fig{margin:0}#calc{color:#20647a;font-weight:600}@media(max-width:880px){main{display:block}body{padding:20px}table{font-size:15px}nav{gap:10px}button,select{font-size:15px}}
</style><h1>第三食堂接入后，哪段路会多走人？</h1><p>华南理工大学大学城校区　 /　 模拟周一午餐步行　 /　 朱柘名、赵粟</p>
<nav><label>需求样本<select id="rep"><option value="1">第一组</option><option value="2">第二组</option></select></label><label>三饭分配概率<select id="pr"><option>20</option><option selected>40</option><option>60</option></select> %</label><label>路径长度<select id="delta"></select></label></nav>
<div id="options"><button data-s="A">A　接入前</button><button data-s="B">B　地面入口</button><button data-s="C">C　二层侧路</button><button data-s="D">D　东侧步道</button></div>
<main><figure id="fig"><img id="map" alt="所选方案的坡底局部图"><figcaption class="cap" id="caption"></figcaption></figure><div><h2 id="tit"></h2><table id="data"></table><h2 id="moment"></h2><input aria-label="五分钟时段" type="range" min="0" max="17" step="1" value="9" id="time"><table id="interval"></table><p id="calc"></p></div></main>
<footer>数值来自两组各 16 个已完成的 SUMO 情景。滑块显示每五分钟的节点通过量，峰值取各点自己的最高时段。未模拟推挤、容量和排队。两处通过人次不能相加。分配概率为实验假设，位置和高差待实测。地图基于 © OpenStreetMap contributors 与规划总平面补绘。</footer>
<script>const runs=@@DATA@@,imgs=@@IMAGES@@;
const id=x=>document.getElementById(x),fmt=x=>Number(x).toLocaleString('en-US',{maximumFractionDigits:3}),buttons=[...document.querySelectorAll('[data-s]')];let s='C';
function configure(){let sel=id('delta'),ls=id('pr').value==='40'?({C:[10,25],D:[-5,1,5,15]}[s]||[]):[];sel.innerHTML='<option value="">原画法</option>'+ls.map(x=>'<option value="'+(x>0?'+':'')+x+'m">'+(x>0?'+':'')+x+' 米</option>').join('');sel.disabled=!ls.length;buttons.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.s===s)));sync()}
function sync(){
const q=id('pr').value,m=runs[id('rep').value],k=s=='A'?'A0':s+q+id('delta').value,a=m.B40,other=s==='B'?'A':'B',b=m[other==='A'?'A0':'B'+q],c=m[k],i=Number(id('time').value),d=c.flow[i],e=b.flow[i];
id('map').src=imgs[s];id('caption').textContent=({A:'接入前的旧路网。A 与 B 的人口和就餐目的地同时变化。',B:'橙线为通往地面入口的路。A 与 B 只能作整体比较。',C:'橙线为斜坡直通二层的候选路线。与 B 配对比较。',D:'橙线为东侧步道。与 B 配对比较。'})[s]+(id('delta').value?' 仅变更有效长度，图形保持不变。':'');
id('tit').textContent='午间行程与路口峰值';
function fill(table,arr){id(table).innerHTML='<thead><tr><th>指标</th><th>'+other+' 参照</th><th>'+s+' 所选</th></tr></thead><tbody>'+arr.map(([t,u,v])=>'<tr><td>'+t+'</td><td>'+fmt(u)+'</td><td>'+fmt(v)+'</td></tr>').join('')+'</tbody>'}
fill('data',[['步行趟数',b.walks,c.walks],['去三饭的趟数',b.to_new,c.to_new],['坡底峰值',b.I109,c.I109],['相邻路口峰值',b.I048,c.I048],['每趟平均秒数',b.mean_s,c.mean_s],['使用候选路的趟数',+b.side + +b.east,+c.side + +c.east]]);
id('moment').textContent=d.start+' 起的五分钟内';fill('interval',[['坡底 I109',e.I109,d.I109],['相邻 I048',e.I048,d.I048],['东岔 I028',e.I028,d.I028]]);
id('calc').textContent=s==='A'||s==='B'?'A 与 B 相差 4,648 名假设新增住户。':'所选时段，相邻路口比 B '+(+d.I048===+e.I048?'没有变化。':(+d.I048>+e.I048?'多 ':'少 ')+fmt(Math.abs(d.I048-e.I048))+' 人次。');
}
buttons.forEach(b=>b.onclick=()=>{s=b.dataset.s;configure()});id('pr').onchange=configure;id('rep').onchange=sync;id('time').oninput=sync;id('delta').onchange=sync;configure();
</script></html>"""
s=s.replace('@@DATA@@',json.dumps(data,ensure_ascii=False)).replace('@@IMAGES@@',json.dumps(imgs))
(folder/'compare.html').write_text(s)
