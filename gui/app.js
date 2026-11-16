(() => {
  'use strict';
  const data=window.STUDY_DATA;
  if(!data){document.getElementById('run-status').textContent='缺少回放数据，请先运行 build_gui.py';return;}
  const $=id=>document.getElementById(id), registry=data.registry, points=registry.points;
  const pointMap=Object.fromEntries(points.map(p=>[p.id,p]));
  const runs=data.runs, days=runs[0].report.days||7, maxTime=days*86400-1, colors={C_student:'#2567d7',E_student:'#1499a9',D_staff:'#8b67bd',commuter_staff:'#c47b31'};
  const groupNames={C_student:'C区学生',E_student:'E区学生',D_staff:'D区教职工',commuter_staff:'通勤教职工'};
  const state={run:0,day:0,clock:44100,point:'B031',playing:false,speed:600,zoom:1,panX:0,panY:0};
  let lastFrame=0,lastTextUpdate=0,lastChartKey='',lastActors=[],currentOccupancy={};
  const canvas=$('map'),ctx=canvas.getContext('2d'),frame=canvas.parentElement;
  let width=0,height=0,scale=1;
  const bounds={minX:-25,maxX:1080,minY:-25,maxY:1450},cx=(bounds.minX+bounds.maxX)/2,cy=(bounds.minY+bounds.maxY)/2;
  function formatTime(t){t=Math.max(0,Math.floor(t));return [Math.floor(t/3600)%24,Math.floor(t%3600/60),t%60].map(v=>String(v).padStart(2,'0')).join(':');}
  const totalTime=()=>state.day*86400+state.clock;
  function lastBefore(array,t,key){let lo=0,hi=array.length-1,answer=-1;while(lo<=hi){const mid=(lo+hi)>>1;if(key(array[mid])<=t){answer=mid;lo=mid+1;}else hi=mid-1;}return answer;}
  function pointName(id){const p=pointMap[id];return p?(p.display_name||p.label):id;}
  for(const run of runs){
    run.byAgent={};run.agentMap=Object.fromEntries(run.agents.map(a=>[a.id,a]));run.pickupMap=Object.fromEntries(run.pickup.map(p=>[p.trip,p]));
    for(const track of run.tracks)(run.byAgent[track.agent]||=[]).push(track);
    for(const tracks of Object.values(run.byAgent))tracks.sort((a,b)=>a.depart-b.depart);
    run.dailyTrips=run.report.daily_trip_counts||Array(days).fill(0);if(days===1)run.dailyTrips=[run.report.sumo_person_trips];else if(!run.report.daily_trip_counts)for(const track of run.tracks)run.dailyTrips[Math.min(days-1,Math.floor(track.depart/86400))]++;
  }
  for(let d=0;d<days;d++){const option=document.createElement('option');option.value=d;const date=new Date((runs[0].assumptions.start_date||'2026-11-16')+'T00:00:00');date.setDate(date.getDate()+d);option.textContent=`${date.getMonth()+1}/${date.getDate()} · 周${['日','一','二','三','四','五','六'][date.getDay()]}`;$('day-select').append(option);}
  const cats={building:'建筑',sports:'运动场地',facility:'其他设施',shop:'店铺',gate:'校门',intersection:'路口'};
  const groups={};
  for(const p of points)(groups[p.category]||=[]).push(p);
  for(const [category,list] of Object.entries(groups)){
    const group=document.createElement('optgroup');group.label=cats[category]||category;
    for(const p of list){const option=document.createElement('option');option.value=p.id;option.textContent=`${p.id} · ${p.display_name||p.label}`;group.append(option);}
    $('point-select').append(group);
  }
  $('point-select').value=state.point;
  $('point-total').textContent=points.length;
  $('population-total').textContent=runs[0].report.agents.toLocaleString('zh-CN');$('day-total').textContent=days;
  const groupsCount=runs[0].report.sample_groups;$('population-rule').textContent=`C 区 ${groupsCount.C_student} 人、E 区 ${groupsCount.E_student} 人、D 区 ${groupsCount.D_staff} 人、通勤 ${groupsCount.commuter_staff} 人；C15 按普通宿舍参与。`;
  $('model-scope').textContent=runs[0].report.pedestrian_model==='nonInteracting'?'活动流模式：未模拟人与人之间的物理推挤。':'基线行人模式：striping。';
  $('run-status').textContent=runs.every(r=>r.report.ready_for_user_review)?'两组均已通过规则校验':'结果仍有待核对项目';$('run-status').className='ok';
  function screen(x,y){return [width/2+(x-cx)*scale+state.panX,height/2-(y-cy)*scale+state.panY];}
  function world(x,y){return [cx+(x-width/2-state.panX)/scale,cy-(y-height/2-state.panY)/scale];}
  function resizeMap(){const box=frame.getBoundingClientRect(),dpr=window.devicePixelRatio||1;width=box.width;height=box.height;
    if(canvas.width!==Math.round(width*dpr)||canvas.height!==Math.round(height*dpr)){canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);}
    ctx.setTransform(dpr,0,0,dpr,0,0);scale=Math.min((width-70)/(bounds.maxX-bounds.minX),(height-45)/(bounds.maxY-bounds.minY))*state.zoom;
  }
  function samplePosition(track,t){const a=track.samples;if(!a.length)return null;let idx=lastBefore(a,t,p=>p[0]);if(idx<0)idx=0;
    const x=a[idx],next=a[Math.min(idx+1,a.length-1)],k=next[0]===x[0]?0:Math.max(0,Math.min(1,(t-x[0])/(next[0]-x[0])));
    return [(x[1]+(next[1]-x[1])*k)/10,(x[2]+(next[2]-x[2])*k)/10];
  }
  function applyReplayDay(run,day,payload){
    run.tracks=payload.tracks;run.stays=payload.stays;run.pickup=payload.pickup;
    run.byAgent={};run.pickupMap=Object.fromEntries(run.pickup.map(p=>[p.trip,p]));
    for(const track of run.tracks)(run.byAgent[track.agent]||=[]).push(track);
    for(const tracks of Object.values(run.byAgent))tracks.sort((a,b)=>a.depart-b.depart);
    run.appliedDay=day;run.loading=false;
  }
  window.CAMPUS_DAY_DATA=(runIndex,day,payload)=>{
    const run=runs[runIndex];(run.dayCache||={})[day]=payload;
    if(state.run===runIndex&&state.day===day){applyReplayDay(run,day,payload);render(true);}
  };
  function ensureReplayDay(){
    const run=runs[state.run];if(!run.lazyReplay||run.appliedDay===state.day)return;
    run.dayCache||={};run.requestedDays||={};
    if(run.dayCache[state.day]){applyReplayDay(run,state.day,run.dayCache[state.day]);return;}
    if(run.requestedDays[state.day])return;
    run.requestedDays[state.day]=true;run.loading=true;
    const script=document.createElement('script');script.src=run.day_files[state.day];
    script.onerror=()=>{run.loading=false;run.loadError=true;delete run.requestedDays[state.day];$('live-status').textContent='轨迹文件暂未载入，采集点统计仍可查看。';};
    document.head.append(script);
  }
  function snapshot(){const run=runs[state.run],t=totalTime(),actors=[],occupancy={};let outside=0;
    for(const agent of run.agents){const tracks=run.byAgent[agent.id]||[],i=lastBefore(tracks,t,v=>v.depart),track=tracks[i];
      if(track&&t<track.arrival){const pos=samplePosition(track,t);if(!pos)continue;const pick=run.pickupMap[track.id];
        const waiting=pick&&pick.start<=t&&t<pick.end;
        const riding=(track.ride_periods||[]).some(v=>v[0]<=t&&t<v[1]);
        actors.push({agent,track,pos,mode:waiting?'pickup':riding?'bicycle':'walk'});
        if(waiting)occupancy[pick.gate]=(occupancy[pick.gate]||0)+1;
      }else{const stays=run.stays[agent.id]||[],j=lastBefore(stays,t,v=>v.from),stay=stays[j];
        if(stay&&t<stay.until){if(stay.outside||(agent.group==='commuter_staff'&&stay.venue===agent.home)){outside++;continue;}occupancy[stay.venue]=(occupancy[stay.venue]||0)+1;}
      }
    }
    // Pickup waits are both a continuous SUMO person stage and a venue stay;
    // the active-trip branch above handles them once.
    if(run.sampled_trajectories){const b=Math.max(0,Math.min(days*96-1,Math.floor(t/900)-1));for(const p of points)occupancy[p.id]=run.point_bins[p.id]?.[b]?.[3]||0;}
    return {actors,occupancy,outside};
  }
  function drawMap(shot){resizeMap();ctx.clearRect(0,0,width,height);
    ctx.lineCap='round';
    for(const road of registry.roads){ctx.beginPath();road.shape.forEach((v,i)=>{const q=screen(...v);i?ctx.lineTo(...q):ctx.moveTo(...q);});
      ctx.strokeStyle=road.id.startsWith('e_')?'#9cb7bc':'#d5dde4';ctx.lineWidth=road.id.startsWith('e_')?1.15:1.3;ctx.stroke();}
    for(const p of points){if(!p.polygons?.length)continue;ctx.beginPath();
      for(const poly of p.polygons){poly.xy.forEach((v,i)=>{const q=screen(...v);i?ctx.lineTo(...q):ctx.moveTo(...q);});ctx.closePath();}
      ctx.fillStyle=p.category==='sports'?'#e1ecd8':'#dfe7ee';ctx.fill('evenodd');ctx.strokeStyle='#c3ced6';ctx.lineWidth=.65;ctx.stroke();
    }
    const show=$('show-points').checked,bin=Math.min(days*96-1,Math.floor(totalTime()/900));
    for(const p of points){const [x,y]=screen(...p.xy);if(x<-20||y<-20||x>width+20||y>height+20)continue;
      const n=shot.occupancy[p.id]||0,traffic=(runs[state.run].point_bins[p.id]?.[bin]||[])[2]||0;
      if(show||p.id===state.point||n){
        const radius=p.category==='intersection'?Math.min(6,1.4+Math.sqrt(traffic)*.7):p.category==='gate'?3:2;
        ctx.beginPath();ctx.arc(x,y,radius,0,Math.PI*2);ctx.fillStyle=p.category==='gate'?'#d99431':p.category==='intersection'?'#9ba7b4':'#7395b7';ctx.fill();
      }
      if(n&&p.category!=='intersection'){ctx.beginPath();ctx.arc(x,y,5+Math.sqrt(n)*1.5,0,Math.PI*2);ctx.fillStyle='#2468d722';ctx.fill();}
      const code=p.label.match(/^[ABCDE]\d+/)?.[0];
      const short={'第一饭堂':'一饭','第二饭堂':'二饭','图书馆':'图书馆','校医院':'校医院','生活区田径场':'生活田径场','教学区田径场':'教学田径场','体育馆':'体育馆','麦当劳':'麦当劳'}[p.label];
      if(code||short){ctx.font=`${code?11:10}px -apple-system, sans-serif`;ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillStyle='#3e5266';ctx.fillText(code||short,x,y);}
      if(n){ctx.beginPath();ctx.arc(x+11,y-10,Math.max(8,String(n).length*3+2),0,Math.PI*2);ctx.fillStyle=p.category==='gate'?'#c88c2d':'#2f6cba';ctx.fill();ctx.font='10px -apple-system,sans-serif';ctx.fillStyle='#fff';ctx.textAlign='center';ctx.fillText(n,x+11,y-10);}
      if(p.id===state.point){ctx.beginPath();ctx.arc(x,y,9,0,Math.PI*2);ctx.strokeStyle='#1b5dcc';ctx.lineWidth=2;ctx.stroke();}
    }
    for(const a of shot.actors){const [x,y]=screen(...a.pos);ctx.fillStyle=a.mode==='pickup'?'#c98a24':a.mode==='bicycle'?'#21876b':colors[a.agent.group];ctx.beginPath();
      if(a.mode==='bicycle'){ctx.moveTo(x,y-4.5);ctx.lineTo(x-3.7,y+3.5);ctx.lineTo(x+3.7,y+3.5);ctx.closePath();}
      else if(a.mode==='pickup'){ctx.rect(x-2.4,y-2.4,4.8,4.8);}else ctx.arc(x,y,2.5,0,Math.PI*2);ctx.fill();
    }
    ctx.fillStyle='#6c7c89';ctx.font='11px -apple-system,sans-serif';ctx.textAlign='left';ctx.fillText('N ↑',16,22);
    const meter=100*scale;ctx.strokeStyle='#71808d';ctx.lineWidth=1.2;ctx.beginPath();ctx.moveTo(18,height-20);ctx.lineTo(18+meter,height-20);ctx.stroke();ctx.fillText('100 m',18,height-27);
  }
  function configureChart(id){const c=$(id),box=c.getBoundingClientRect(),dpr=window.devicePixelRatio||1;c.width=Math.round(box.width*dpr);c.height=Math.round(box.height*dpr);const context=c.getContext('2d');context.setTransform(dpr,0,0,dpr,0,0);return {c:context,w:box.width,h:box.height};}
  function pointChart(){const {c,w,h}=configureChart('point-chart'),left=27,right=8,top=13,bottom=24;
    const rows=runs.map(r=>(r.point_bins[state.point]||[]).slice(state.day*96,(state.day+1)*96));const series=rows.map(a=>a.map(v=>v[0]+v[2]));
    const max=Math.max(1,...series.flat()),x=i=>left+i/95*(w-left-right),y=v=>h-bottom-v/max*(h-top-bottom);
    c.strokeStyle='#e8edf3';c.lineWidth=1;c.font='10px -apple-system,sans-serif';c.fillStyle='#7d8998';c.textAlign='right';
    for(let i=0;i<=2;i++){const v=max*i/2;c.beginPath();c.moveTo(left,y(v));c.lineTo(w-right,y(v));c.stroke();c.fillText(Number.isInteger(v)?v:v.toFixed(1),left-5,y(v)+3);}
    for(let s=0;s<2;s++){c.strokeStyle=s===0?'#2468d7':'#d99431';c.lineWidth=1.5;c.beginPath();series[s].forEach((v,i)=>{i?c.lineTo(x(i),y(v)):c.moveTo(x(i),y(v));});c.stroke();}
    c.textAlign='center';for(const i of [0,24,48,72,95])c.fillText(i===95?'24:00':`${String(i/4).padStart(2,'0')}:00`,x(i),h-5);
    const ix=Math.min(95,Math.floor(state.clock/900));c.strokeStyle='#93a6ba';c.setLineDash([3,3]);c.beginPath();c.moveTo(x(ix),top);c.lineTo(x(ix),h-bottom);c.stroke();c.setLineDash([]);
  }
  function dailyChart(){const {c,w,h}=configureChart('daily-chart'),max=Math.max(...runs.flatMap(r=>r.dailyTrips)),left=25,bottom=22,available=w-left-8;
    c.font='10px -apple-system,sans-serif';c.fillStyle='#7d8998';c.textAlign='right';c.fillText(max,left-4,12);c.fillText('0',left-4,h-bottom);
    for(let day=0;day<days;day++){const group=available/days,x=left+(day+.5)*group,bw=Math.min(12,group*.27);
      for(let r=0;r<2;r++){const value=runs[r].dailyTrips[day],bar=value/max*(h-bottom-14);c.fillStyle=r===0?'#2468d7':'#d99431';c.fillRect(x+(r?1:-bw-1),h-bottom-bar,bw,bar);}
      c.fillStyle='#7d8998';c.textAlign='center';c.fillText(String(day+1),x,h-5);
    }
  }
  function comparison(){const rows=[['出行次数','sumo_person_trips'],['骑行阶段','bicycle_ride_stages'],['实际骑行人数','actual_bicycle_riders'],['取餐事件','pickup_events'],['允许范围内的迟到','approved_late_arrivals'],['午间提前离场','approved_noon_early_exits'],['超限迟到 / 行程重叠',null]];
    const table=document.createElement('table'),head=document.createElement('tr');for(const text of ['指标','运行 A','运行 B']){const th=document.createElement('th');th.textContent=text;head.append(th);}table.append(head);
    for(const [name,key] of rows){const tr=document.createElement('tr'),title=document.createElement('td');title.textContent=name;tr.append(title);
      for(const run of runs){const td=document.createElement('td');td.className='num';td.textContent=key?(run.report[key]??'—'):`${run.report.unapproved_or_excess_late_arrivals} / ${run.report.overlapping_agent_trips}`;tr.append(td);}table.append(tr);}
    $('comparison').replaceChildren(table);
  }
  function selectedPoint(){const p=pointMap[state.point];$('point-name').textContent=p.display_name||p.label;$('point-id').textContent=p.id;$('lat').textContent=p.lat;$('lon').textContent=p.lon;
    $('coordinate-note').textContent=p.category==='intersection'?'道路交叉口：按实际轨迹的路口经过事件计数。':p.category==='gate'?'校门接入 / 取餐点：位置类型请查看坐标来源。':'场所参考点：到达 / 离开与在场人数来自实际出行阶段。';
    if(p.access){$('access-note').textContent=`路由接入：${p.access.lat}, ${p.access.lon}；距场所参考点约 ${Number(p.access.offset_m||0).toFixed(1)} 米。来源状态：${p.geometry_status}。${p.function==='administration'?'用途已由用户确认为行政楼。':''}`;}
    else $('access-note').textContent=`网络节点 ${p.node_id||p.source_id}；来源状态：${p.geometry_status}。`;
    const a=runs[state.run].point_bins[p.id]||[];$('weekly-count').textContent=a.reduce((s,v)=>s+v[0]+v[2],0);$('daily-count').textContent=a.slice(state.day*96,(state.day+1)*96).reduce((s,v)=>s+v[0]+v[2],0);
    $('chart-label').textContent=p.category==='intersection'?'日内经过次数':'日内到达次数';
  }
  function updateText(shot){const counts={walk:0,bicycle:0,pickup:0};for(const actor of shot.actors)counts[actor.mode]++;
    $('clock').textContent=formatTime(state.clock);$('time').value=Math.floor(state.clock);$('day-select').value=state.day;
    $('occupancy-label').textContent=runs[state.run].sampled_trajectories?'最近15分钟末在场':'当前在场';
    $('live-status').textContent=(runs[state.run].loading?'载入当日轨迹 · ':runs[state.run].sampled_trajectories?'300 人抽样 · ':'')+`步行 ${counts.walk} · 骑行 ${counts.bicycle} · 取餐停留 ${counts.pickup} · 校外 ${shot.outside}`;
    $('trip-total').textContent=runs[state.run].report.sumo_person_trips.toLocaleString('zh-CN');$('occupancy').textContent=shot.occupancy[state.point]||0;
    $('moving-total').textContent=`${shot.actors.length} 人在出行 / 取餐阶段${runs[state.run].sampled_trajectories?'（抽样）':''}`;
    const body=$('activity-table'),fragment=document.createDocumentFragment();
    for(const actor of shot.actors.slice(0,12)){const tr=document.createElement('tr');for(const text of [actor.agent.id.replace('agent','人员 '),actor.mode==='bicycle'?'骑行':actor.mode==='pickup'?'取餐等待':'步行',pointName(actor.track.origin),pointName(actor.track.destination)]){const td=document.createElement('td');td.textContent=text;tr.append(td);}fragment.append(tr);}
    if(!shot.actors.length){const tr=document.createElement('tr'),td=document.createElement('td');td.colSpan=4;td.textContent='此时没有在途人员，可切换到上课、换课或用餐时段。';tr.append(td);fragment.append(tr);}body.replaceChildren(fragment);
  }
  function render(force=false){ensureReplayDay();const shot=snapshot();lastActors=shot.actors;currentOccupancy=shot.occupancy;drawMap(shot);
    const now=performance.now();if(force||now-lastTextUpdate>300){updateText(shot);lastTextUpdate=now;}
    const key=[state.run,state.day,state.point,Math.floor(state.clock/900),width].join(':');if(force||key!==lastChartKey){selectedPoint();pointChart();lastChartKey=key;}
  }
  function animate(now){if(!state.playing)return;if(lastFrame&&!runs[state.run].loading){let t=Math.min(maxTime,totalTime()+(now-lastFrame)/1000*state.speed);state.day=Math.floor(t/86400);state.clock=t%86400;if(t>=maxTime){state.playing=false;$('play').textContent='▶ 播放';}}
    lastFrame=now;render();if(state.playing)requestAnimationFrame(animate);}
  $('play').addEventListener('click',()=>{state.playing=!state.playing;$('play').textContent=state.playing?'Ⅱ 暂停':'▶ 播放';lastFrame=0;if(state.playing)requestAnimationFrame(animate);else render(true);});
  $('run-select').addEventListener('change',event=>{state.run=Number(event.target.value);lastChartKey='';render(true);});
  $('day-select').addEventListener('change',event=>{state.day=Number(event.target.value);render(true);});
  $('time').addEventListener('input',event=>{state.clock=Number(event.target.value);render(true);});
  $('speed').addEventListener('change',event=>state.speed=Number(event.target.value));
  $('point-select').addEventListener('change',event=>{state.point=event.target.value;render(true);});
  $('fit').addEventListener('click',()=>{state.zoom=1;state.panX=state.panY=0;render(true);});
  $('show-points').addEventListener('change',()=>render(true));
  document.querySelectorAll('[data-time]').forEach(button=>button.addEventListener('click',()=>{state.clock=Number(button.dataset.time);render(true);}));
  let drag=null;
  canvas.addEventListener('pointerdown',event=>{drag={x:event.clientX,y:event.clientY,startX:state.panX,startY:state.panY,moved:false};canvas.setPointerCapture(event.pointerId);});
  canvas.addEventListener('pointermove',event=>{const box=canvas.getBoundingClientRect(),x=event.clientX-box.left,y=event.clientY-box.top;
    if(drag){const dx=event.clientX-drag.x,dy=event.clientY-drag.y;drag.moved||=Math.hypot(dx,dy)>4;state.panX=drag.startX+dx;state.panY=drag.startY+dy;render();return;}
    let nearest=null,best=14;for(const p of points){const v=screen(...p.xy),d=Math.hypot(v[0]-x,v[1]-y);if(d<best){best=d;nearest=p;}}
    const tooltip=$('hover');tooltip.hidden=!nearest;if(nearest){tooltip.textContent=`${nearest.display_name||nearest.label} · ${nearest.id}\n${nearest.lat}, ${nearest.lon}`;tooltip.style.left=Math.max(5,Math.min(width-245,x+12))+'px';tooltip.style.top=Math.max(5,Math.min(height-65,y+12))+'px';}
  });
  canvas.addEventListener('pointerup',event=>{if(drag&&!drag.moved){const box=canvas.getBoundingClientRect(),x=event.clientX-box.left,y=event.clientY-box.top;let id=null,best=18;
      for(const p of points){const v=screen(...p.xy),distance=Math.hypot(v[0]-x,v[1]-y);if(distance<best){best=distance;id=p.id;}}if(id){state.point=id;$('point-select').value=id;render(true);}}
    drag=null;canvas.releasePointerCapture(event.pointerId);});
  canvas.addEventListener('pointerleave',()=>$('hover').hidden=true);
  canvas.addEventListener('wheel',event=>{event.preventDefault();const box=canvas.getBoundingClientRect(),x=event.clientX-box.left,y=event.clientY-box.top,p=world(x,y);
    state.zoom=Math.max(.75,Math.min(7,state.zoom*Math.exp(-event.deltaY*.0015)));scale=Math.min((width-70)/(bounds.maxX-bounds.minX),(height-45)/(bounds.maxY-bounds.minY))*state.zoom;
    state.panX=x-width/2-(p[0]-cx)*scale;state.panY=y-height/2+(p[1]-cy)*scale;render();},{passive:false});
  window.addEventListener('resize',()=>{lastChartKey='';render(true);dailyChart();});
  comparison();render(true);dailyChart();
  // Compact test hook exposes only local presentation state, no remote action.
  window.CAMPUS_REPLAY={getState:()=>({...state}),setTime:t=>{state.day=Math.floor(t/86400);state.clock=t%86400;render(true);},selectPoint:id=>{if(pointMap[id]){state.point=id;$('point-select').value=id;render(true);}}};
})();
