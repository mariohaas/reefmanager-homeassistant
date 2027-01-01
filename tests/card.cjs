const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const createCanvas=()=>({getContext:()=>new Proxy({createLinearGradient:()=>({addColorStop(){}})},{get:(obj,key)=>obj[key]||(()=>{})})});
class N {
 constructor(tag='host'){this.tag=tag;this.children=[];this._text='';this.className='';this.dataset={};this.style={setProperty:(key,val)=>{this.style[key]=val}};this.events={};this.attrs={};this.isConnected=true;}
 append(...nodes){for(const n of nodes){if(n.tag==='fragment')this.children.push(...n.children);else this.children.push(n);}}
 replaceChildren(...n){this.children=[];this.append(...n)}
 set textContent(x){this._text=String(x);this.children=[];}
 get textContent(){return this._text+this.children.map(n=>n.textContent).join(' ')}
 attachShadow(){this.shadowRoot=new N('shadow');return this.shadowRoot}
 setAttribute(k,v){this.attrs[k]=v}
 addEventListener(k,f){this.events[k]=f}
 dispatchEvent(e){globalThis.lastEvent=e}
 getBoundingClientRect(){return {width:this.tag==='canvas'?145:350,height:this.tag==='canvas'?53:600}}
 getContext(){if(this.tag!=='canvas')return null;this.realCanvas=createCanvas(this.width||145,this.height||53);return this.realCanvas.getContext('2d')}
 querySelectorAll(){return []}
}
const custom=new Map(),frames=[];
const sandbox={
 HTMLElement:N, customElements:{get:name=>custom.get(name),define:(name,value)=>custom.set(name,value)},
 ResizeObserver:class{observe(){}disconnect(){}},
 document:{createElement:tag=>new N(tag),createDocumentFragment:()=>new N('fragment'),createTextNode:text=>{const n=new N('text');n.textContent=text;return n}},
 requestAnimationFrame:f=>{frames.push(f);return frames.length},cancelAnimationFrame(){},
 window:{devicePixelRatio:2}, CustomEvent:class{constructor(type,options){this.type=type;Object.assign(this,options)}},
 console,Intl,Date,Map,Set,Math,Number
};
vm.createContext(sandbox); vm.runInContext(fs.readFileSync(require('path').join(__dirname,'../custom_components/reefmanager/reefmanager-overview-card.js'),'utf8'),sandbox);
const C=custom.get('reefmanager-overview-card');assert.ok(C);
function drain(){while(frames.length)frames.shift()();}
const card=new C();card.setConfig({type:'custom:reefmanager-overview-card'});
const states={};
function add(key,state,attributes={},domain='sensor',pref='aquaristik_reefmanager_'){
 const id=domain+'.'+pref+key;states[id]={entity_id:id,state:String(state),attributes:{friendly_name:'ReefManager '+key,...attributes}};
}
const now=Math.floor(Date.now()/1000);
const samples=Array.from({length:1008},(_,i)=>[now-(1007-i)*600,7.8+.05*Math.sin(i/15)]);
add('ph',7.825,{stable:true,rawADC:2106,success:true,state_class:'measurement',icon:'mdi:ph'});
add('temperatur',24.19,{port:34,controls:[],currentTemp:24.19,targetTemp:25,device_class:'temperature',state_class:'measurement'});
add('ph_verlauf',7.82,{samples,sample_format:'[unix_utc_seconds, value]',fresh:true,icon:'mdi:ph'});
add('temperatur_verlauf',24.51,{samples:samples.map(([t,v])=>[t,v+16.9]),sample_format:'[unix_utc_seconds, value]',fresh:true,device_class:'temperature'});
add('ph_volle_stunde',7.8,{icon:'mdi:ph'});
add('temperatur_soll',25,{device_class:'temperature'});
add('verfuegbar','on',{api_errors:{},device_class:'connectivity'},'binary_sensor');
for(const [port,key,name,current_ml,max_ml,days_left] of [[12,'kationen','Kationen',382.4,500,38.2],[13,'anionen','Anionen',382.3,500,38.2],[14,'ca','Ca',463.4,500,185.4],[18,'po4','PO4',369,500,82],[19,'coralwow','CoralWOW',386,500,96.5],[21,'amin','Amin',153,500,191.2],[22,'plankton','[F] Plankton',2727.3,5000,109.1],[27,'kh','KH',348,500,34.8]]){add(key,(100*current_ml/max_ml).toFixed(1),{port,name,container:true,current_ml,max_ml,days_left,unit_of_measurement:'%'});}
add('kh_fuellstand',348,{port:27,max_ml:500,unit_of_measurement:'mL'});
add('other_temp',99,{device_class:'temperature',state_class:'measurement'},'sensor','someone_');
const hass={states,entities:{},devices:{}};
const groups={root:'main',info:'info',ph:'ph',temperature:'temp'};
function register(){
 for (const [id,s] of Object.entries(states)){
  if(id.includes('someone_'))continue;
  const dev=id.includes('verfuegbar')?'main':id.includes('temperatur')?'temp':id.includes('_ph')?'ph':'port'+s.attributes.port;
  groups[dev]=dev;
  hass.entities[id]={platform:'reefmanager',device_id:dev};
 }
 states['binary_sensor.aquaristik_reefmanager_verfuegbar'].attributes.reefmanager_devices=groups;
}
register();
card.hass=hass;drain();
function traverse(n,fn){return [n,...n.children.flatMap(c=>traverse(c,fn))].filter(fn)}
function cls(x){return traverse(card.shadowRoot,n=>n.className.split(' ').includes(x))}
assert.equal(cls('tank').length,8);
assert.deepEqual(cls('metric-value').map(n=>n.textContent),['7,825','24,19']);
assert.equal(card._charts.length,2);
assert.ok(card._charts.every(c=>c.canvas.realCanvas));
assert.ok(cls('ring-number').some(n=>n.textContent==='30,6'));
assert.ok(card._content.textContent.includes('2.727,3'));
assert.ok(card._content.textContent.includes('Verbunden'));
assert.ok(!card._content.textContent.includes('99'));
const first=cls('tank')[0];
first.events.click();
assert.equal(globalThis.lastEvent.detail.entityId,'sensor.aquaristik_reefmanager_kationen');
add('neu',100,{container:true,port:99,name:'Neu',current_ml:500,max_ml:500,days_left:20});
add('amin','unavailable',{container:true,port:21,name:'Amin'});
add('kh',0,{container:true,port:27,name:'KH',current_ml:0,max_ml:500,days_left:0});
add('ph','unavailable',{});
register();card.hass={...hass};drain();
assert.equal(cls('tank').length,9);
assert.equal(cls('metric-value')[0].textContent,'–');
assert.ok(cls('tank').some(n=>n.textContent.includes('KH')&&n.textContent.includes('0,0')&&n.textContent.replace(/\s+/g,' ').includes('0 / 500 ml')));
assert.ok(cls('tank').some(n=>n.textContent.includes('Amin')&&n.textContent.includes('Nicht verfügbar')));
assert.ok(cls('tank').some(n=>n.textContent.includes('Neu')));
console.log('PASS: 8/9 containers; pH/temperature detection; chart canvas; details event; unavailable and zero distinct; unrelated sensors excluded.');

hass.user={is_admin:true};
card.hass=hass;drain();
let opened='';
sandbox.window.history={pushState:(_a,_b,path)=>{opened=path}};
sandbox.window.dispatchEvent=()=>{};
for (const [name,index,target] of [['connection',0,'info'],['metric',0,'ph'],['metric',1,'temp'],['tank',7,'port27'],['tank',6,'port22']]){
 cls(name)[index].events.click();
 assert.equal(opened,'/config/devices/device/'+target);
}
hass.entities['sensor.extra']={platform:'reefmanager',device_id:'second'};
states['sensor.extra']={entity_id:'sensor.extra',state:'1',attributes:{}};
card.hass={...hass};drain();
assert.ok(card._content.textContent.includes('Mehrere ReefManager'));
card.setConfig({device_id:'main',type:'custom:reefmanager-overview-card'});drain();
assert.equal(cls('tank').length,9);
console.log('PASS: child routes, standalone, multiple controllers, non-admin');
