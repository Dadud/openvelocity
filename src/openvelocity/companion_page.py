"""The settings page of the companion app. Plain HTML and JavaScript, nothing loaded from outside."""

SETTINGS_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>OpenVelocity settings</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
 body{background:#12141a;color:#e8eaed;font-family:system-ui,sans-serif;margin:0;padding:1.2rem}
 main{max-width:44rem;margin:auto} a{color:#9fd0a8} h1{font-size:1.3rem;margin:.4rem 0 1rem}
 h2{font-size:1rem;color:#9fd0a8;margin:0 0 .8rem}
 section{background:#1b1e26;border:1px solid #2a2e3a;border-radius:8px;padding:1rem;margin-bottom:1rem}
 .row{display:grid;grid-template-columns:9rem 1fr 7rem;gap:.8rem;align-items:center;margin:.55rem 0}
 .two{display:grid;grid-template-columns:repeat(auto-fit,minmax(17rem,1fr));gap:0 1.5rem}
 .two .row{grid-template-columns:8rem 1fr}
 input[type=range]{accent-color:#5aa56a;width:100%}
 input[type=number],select,button{background:#242835;color:inherit;border:1px solid #3a4052;border-radius:5px;padding:.4rem .6rem;font:inherit}
 input[type=number]{width:4rem} .row>span{white-space:nowrap} button{cursor:pointer} button:disabled{opacity:.45;cursor:default}
 button[aria-pressed=true],#save:enabled{background:#2f6b40;border-color:#5aa56a}
 @media(max-width:30rem){.row{grid-template-columns:1fr auto}.row>input[type=range]{grid-column:1/-1;grid-row:2}}
 :focus-visible{outline:2px solid #9fd0a8;outline-offset:2px}
 .bar{display:flex;flex-wrap:wrap;gap:.5rem;align-items:center}
 .note{color:#aab0bd;font-size:.9rem;margin:.6rem 0 0}
 #message{min-height:1.4rem;margin:.6rem 0 0} .bad{color:#f0a0a0}
 #where{background:#4a3c14;border-radius:5px;padding:.5rem .8rem;margin-bottom:1rem}
</style></head><body><main>
<a href="/">Live view</a>
<h1>Wheel settings</h1>
<div id="where">Loading…</div>
<div id="all" hidden>
<section><h2>Profile</h2>
 <div class="bar" id="tabs"></div>
 <p class="note" id="using"></p>
 <div id="sliders"></div>
 <p class="note">Force rises gradually after a change, and drops at once.</p>
</section>
<section><h2>Screen</h2><div id="screen"></div></section>
<section><h2>Menu controls</h2><div class="two" id="controls"></div>
 <p class="note">While the menu is open, games don't see these controls. When it is closed, only the one that opens it is kept from games.</p>
</section>
<section>
 <div class="bar"><button id="save">Save to wheel</button><button id="undo">Undo changes</button>
 <button id="defaults">Defaults</button><button id="export">Export file</button>
 <button id="import">Import file</button><input type="file" id="file" accept=".json" hidden></div>
 <p id="message" role="status"></p>
</section>
</div></main>
<script>
const $=id=>document.getElementById(id);
const SLIDERS=[['rotation','Rotation',90,2600,10,'°'],['force','Force',0,100,1,'%'],['spring','Center spring',0,100,1,'%'],
 ['damper','Damping',0,100,1,'%'],['smoothing','Smoothing',0,100,1,'%']];
const JOBS=[['open','Open and close'],['back','Back'],['previous','Previous'],['next','Next'],['less','Less'],['more','More'],
 ['dial_less','Less (dial)'],['dial_more','More (dial)']];
const NAMES={none:'Nothing',back:'BACK',select:'SELECT',up:'D-pad up',right:'D-pad right',down:'D-pad down',left:'D-pad left',
 e1_left:'E1 left',e1_right:'E1 right',e2_left:'E2 left',e2_right:'E2 right'};
const KIND='openvelocity-settings';
let wheel=null,draft=null,first=null,choices=[],shown=0,busy=false,connected=true;
const copy=v=>JSON.parse(JSON.stringify(v)),same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const dirty=()=>!same(wheel,draft);
function say(text,bad){$('message').textContent=text;$('message').className=bad?'bad':''}
function slider(box,[key,label,low,high,step,unit],get,set){
 const row=document.createElement('div');row.className='row';
 const l=document.createElement('label'),r=document.createElement('input'),end=document.createElement('span'),n=document.createElement('input');
 l.textContent=label;l.htmlFor='n-'+key;r.type='range';n.type='number';n.id='n-'+key;r.setAttribute('aria-label',label);
 for(const i of [r,n]){i.min=low;i.max=high;i.step=step;i.value=get()}
 n.step=1;
 const put=v=>{set(v);r.value=n.value=v;buttons()};
 r.oninput=()=>put(+r.value);
 n.onchange=()=>put(Math.min(high,Math.max(low,Math.round(+n.value)||low)));
 end.append(n,' '+unit);row.append(l,r,end);box.append(row)}
function buttons(){
 const d=dirty();$('save').disabled=!d||busy||!connected;$('undo').disabled=!d||busy;$('defaults').disabled=busy;
 for(const b of $('tabs').querySelectorAll('[data-n]'))b.setAttribute('aria-pressed',+b.dataset.n===shown);
 $('using').textContent=draft.active===shown?'The wheel uses this profile.':'The wheel uses profile '+(draft.active+1)+'.';
 $('use').disabled=draft.active===shown}
function draw(){
 $('tabs').replaceChildren();
 for(let i=0;i<4;i++){const b=document.createElement('button');b.textContent='Profile '+(i+1);b.dataset.n=i;b.onclick=()=>{shown=i;draw()};$('tabs').append(b)}
 const use=document.createElement('button');use.id='use';use.textContent='Use this profile';use.onclick=()=>{draft.active=shown;buttons()};$('tabs').append(use);
 $('sliders').replaceChildren();
 for(const s of SLIDERS)slider($('sliders'),s,()=>draft.profiles[shown][s[0]],v=>{draft.profiles[shown][s[0]]=v});
 $('screen').replaceChildren();
 slider($('screen'),['brightness','Brightness',10,100,10,'%'],()=>draft.brightness,v=>{draft.brightness=v});
 $('controls').replaceChildren();
 for(const [job,label] of JOBS){
  const row=document.createElement('div');row.className='row';
  const l=document.createElement('label'),s=document.createElement('select');l.textContent=label;l.htmlFor=s.id='c-'+job;
  for(const c of choices){const o=document.createElement('option');o.value=c;o.textContent=NAMES[c]||'Rim button '+c.slice(4);s.append(o)}
  s.value=draft.controls[job];
  s.onchange=()=>{ // a control can only have one job: the other one takes this job's old control
   const old=draft.controls[job];
   if(s.value!=='none')for(const [j] of JOBS)if(j!==job&&draft.controls[j]===s.value)draft.controls[j]=old;
   draft.controls[job]=s.value;draw();$('c-'+job).focus()};
  row.append(l,s);$('controls').append(row)}
 buttons()}
async function ask(path,body){
 const r=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
 return {status:r.status,body:await r.json()}}
async function refresh(){
 if(busy)return;
 let got;try{got=await ask('/api/settings')}catch(e){connected=false;$('where').textContent='The companion has stopped.';if(draft)buttons();return}
 if(busy)return;
 connected=got.status===200;
 $('where').textContent=!connected?got.body.error:got.body.simulated?'Simulated wheel. Nothing here reaches a real one.':'Connected.';
 if(!connected){if(draft)buttons();return}
 if(!draft){wheel=got.body.settings;draft=copy(wheel);first=got.body.defaults;choices=got.body.controls;shown=wheel.active;$('all').hidden=false;draw();return}
 if(!same(got.body.settings,wheel)){
  if(!dirty()){wheel=got.body.settings;draft=copy(wheel);draw();say('Updated from the wheel.')}
  else say('The settings also changed on the wheel. Saving will ask which to keep.')}
 buttons()}
async function save(){
 busy=true;buttons();
 try{
  let got=await ask('/api/settings',{settings:draft,expected:wheel});
  if(got.status===409&&confirm('The settings were changed on the wheel in the meantime. Replace them with yours?'))
   got=await ask('/api/settings',{settings:draft,expected:got.body.settings});
  if(got.status===200){wheel=got.body.settings;draft=copy(wheel);draw();say('Saved.')}
  else say(got.status===409?'Not saved.':'Not saved: '+got.body.error,true)
 }catch(e){say('Not saved: the companion does not answer.',true)}
 busy=false;buttons()}
$('save').onclick=save;
$('undo').onclick=()=>{draft=copy(wheel);draw();say('')};
$('defaults').onclick=()=>{draft=copy(first);draw();say('Defaults filled in. They count once you save.')};
$('export').onclick=()=>{
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify({format:KIND,settings:draft},null,1)],{type:'application/json'}));
 a.download='openvelocity-settings.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};
$('import').onclick=()=>$('file').click();
$('file').onchange=async()=>{
 const f=$('file').files[0];$('file').value='';if(!f)return;
 try{
  if(f.size>16384)throw Error('the file is too big');
  let data;try{data=JSON.parse(await f.text())}catch(e){throw Error('this is not a settings file')}
  if(!data||data.format!==KIND)throw Error('this is not a settings file');
  const got=await ask('/api/settings/check',{settings:data.settings});
  if(got.status!==200)throw Error(got.body.error);
  draft=got.body.settings;draw();say('Filled in from the file. Look it over, then save.')
 }catch(e){say('Not imported: '+e.message,true)}};
addEventListener('beforeunload',e=>{if(draft&&dirty())e.preventDefault()});
refresh();setInterval(refresh,1000);
</script></body></html>"""
