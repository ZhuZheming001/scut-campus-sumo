// Observable day switching and sampling labels, without a browser or network.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const elements=new Map(),scripts=[];
const context=new Proxy({}, {get:(o,k)=>o[k]||(()=>{})});
function element(tag='div') {return {tag,children:[],checked:true,value:'',textContent:'',style:{},parentElement:{getBoundingClientRect:()=>({width:800,height:600})},append(...xs){this.children.push(...xs)},replaceChildren(...xs){this.children=xs},getBoundingClientRect:()=>({width:800,height:600}),getContext:()=>context,addEventListener(){},removeAttribute(){},setPointerCapture(){},releasePointerCapture(){}};}
const document={getElementById:id=>{if(!elements.has(id))elements.set(id,element(id==='map'?'canvas':'div'));return elements.get(id)},createElement:element,createDocumentFragment:()=>element(),querySelectorAll:()=>[],head:{append:s=>scripts.push(s)}};
const point={id:'B031',label:'第一饭堂',category:'building',xy:[100,100],lat:'23.00000000',lon:'113.00000000',geometry_status:'test'};
function run(){return {report:{agents:18700,days:14,sumo_person_trips:140000,daily_trip_counts:Array(14).fill(10000),sample_groups:{C_student:11900,E_student:6000,D_staff:300,commuter_staff:500},ready_for_user_review:true,pedestrian_model:'nonInteracting'},agents:[{id:'agent000',group:'C_student',home:'B031'}],tracks:[],stays:{},pickup:[],assumptions:{start_date:'2026-11-16'},point_bins:{B031:Array.from({length:14*96},()=>[1,1,1,18200])},sampled_trajectories:true,lazyReplay:true,day_files:Array.from({length:14},(_,i)=>`day${i+1}.js`)}}
const window={STUDY_DATA:{registry:{points:[point],roads:[]},runs:[run(),run()]},devicePixelRatio:1,addEventListener(){}};
vm.runInNewContext(fs.readFileSync(require('path').join(__dirname,'../gui/app.js'),'utf8'),{window,document,performance:{now:()=>1},requestAnimationFrame(){}});
assert.equal(elements.get('population-total').textContent,'18,700');assert.equal(elements.get('day-select').children.length,14);assert.equal(scripts[0].src,'day1.js');
window.CAMPUS_DAY_DATA(0,0,{tracks:[],stays:{},pickup:[]});
window.CAMPUS_REPLAY.setTime(7*86400+44100);assert.equal(scripts.at(-1).src,'day8.js');
const offset=7*86400;
window.CAMPUS_DAY_DATA(0,7,{tracks:[{id:'trip-day8',agent:'agent000',origin:'B031',destination:'B031',depart:offset+44000,arrival:offset+45000,samples:[[offset+44000,1000,1000],[offset+45000,1200,1200]],ride_periods:[]}],stays:{},pickup:[]});
assert.equal(window.CAMPUS_REPLAY.getState().day,7);assert(elements.get('moving-total').textContent.includes('1 人'));assert(elements.get('moving-total').textContent.includes('抽样'));assert.equal(elements.get('occupancy').textContent,18200);
console.log('Lazy replay day switching, global times and full-population count labels passed');
