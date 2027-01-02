"""The pages of the companion app. Plain HTML and JavaScript, nothing loaded from outside."""

_NAV = """<nav><b>OpenVelocity</b><a href="/">Live</a><a href="/settings">Settings</a><a href="/firmware">Firmware</a></nav>"""
_NAV_STYLE = """ nav{display:flex;gap:.4rem;align-items:center;flex-wrap:wrap;margin-bottom:1rem} nav b{margin-right:.8rem;font-size:1.1rem}
 nav a{color:#c9d0dc;text-decoration:none;padding:.35rem .8rem;border-radius:5px} nav a:hover{background:#242835}
 nav a[aria-current]{background:#2f6b40;color:#fff}
"""
_HERE = """for(const a of document.querySelectorAll('nav a'))if(a.getAttribute('href')===location.pathname)a.setAttribute('aria-current','page');
"""
_STYLE = """ body{background:#12141a;color:#e8eaed;font-family:system-ui,sans-serif;margin:0;padding:1.2rem;line-height:1.45}
 main{max-width:52rem;margin:auto} a{color:#9fd0a8} h1{font-size:1.3rem;margin:.4rem 0 1rem} h2{font-size:1rem;color:#9fd0a8;margin:0 0 .8rem}
 section{background:#1b1e26;border:1px solid #2a2e3a;border-radius:8px;padding:1rem;margin-bottom:1rem}
 button{background:#242835;color:inherit;border:1px solid #3a4052;border-radius:5px;padding:.5rem .9rem;font:inherit;cursor:pointer}
 button:disabled{opacity:.45;cursor:default} button.main:enabled{background:#2f6b40;border-color:#5aa56a}
 :focus-visible{outline:2px solid #9fd0a8;outline-offset:2px} .note{color:#aab0bd;font-size:.9rem} .bad{color:#f0a0a0}
"""

HOME_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>OpenVelocity</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
""" + _STYLE + _NAV_STYLE + """ .row{display:grid;grid-template-columns:6rem 1fr 3.5rem;gap:.8rem;align-items:center;margin:.55rem 0}
 .row output{text-align:right;font-variant-numeric:tabular-nums}
 .bar{height:12px;background:#2a2e3a;border-radius:6px;position:relative;overflow:hidden}
 .bar i{position:absolute;top:0;bottom:0;left:0;width:0;background:#5aa56a}
 #pressed{display:flex;flex-wrap:wrap;gap:.4rem;min-height:2rem} #pressed span{background:#2f6b40;border-radius:4px;padding:.15rem .6rem}
 dl{display:grid;grid-template-columns:auto 1fr;gap:.3rem 1.2rem;margin:0} dt{color:#aab0bd} dd{margin:0} ul{margin:0;padding-left:1.1rem}
</style></head><body><main>
""" + _NAV + """
<h1 id="wheel" role="status">Looking for the wheel…</h1>
<section><h2>Live controls</h2><div id="axes"></div><div id="pressed"></div></section>
<section id="forcebox" hidden><h2>Force from the game</h2><p id="force"></p></section>
<section><h2>Versions</h2><dl id="versions"></dl></section>
<section><h2>Changes made on the wheel</h2><ul id="changes"></ul></section>
</main>
<script>
""" + _HERE + """const $=id=>document.getElementById(id);
const AXES=[['steering','Steering'],['throttle','Throttle'],['brake','Brake'],['clutch','Clutch']],bars={};
for(const [key,label] of AXES){const r=document.createElement('div'),l=document.createElement('span'),b=document.createElement('div'),i=document.createElement('i'),o=document.createElement('output');
 r.className='row';b.className='bar';l.textContent=label;b.append(i);r.append(l,b,o);$('axes').append(r);bars[key]=[i,o]}
let connected=null;
function list(box,tag,texts){box.replaceChildren(...texts.map(t=>{const e=document.createElement(tag);e.textContent=t;return e}))}
async function tick(){
 try{const s=await (await fetch('/api/state')).json();
  const now=!s.error;if(now!==connected){connected=now;versions()}
  if(s.error)$('wheel').textContent=/^No VelocityOne/i.test(s.error)?'No wheel found. Connect it and switch it on':s.error[0].toUpperCase()+s.error.slice(1);
  const c=s.controls,v=c?c.scaled:{};
  for(const [key] of AXES){const [i,o]=bars[key],x=v[key]??0;
   o.textContent=Math.round(x*100)+'%';
   if(key==='steering'){i.style.left=(x<0?50+x*50:50)+'%';i.style.width=Math.abs(x)*50+'%'}else i.style.width=Math.max(0,x)*100+'%'}
  const held=c?c.buttons.map(b=>typeof b==='number'?'Button '+b:String(b).replaceAll('_',' ')):[];
  if(c&&c.hat)held.push('D-pad '+c.hat);
  list($('pressed'),'span',[...held,...(s.media||[]).map(k=>k.replaceAll('_',' '))]);
  list($('changes'),'li',s.changes.length?s.changes:['None seen yet.']);
 }catch(e){$('wheel').textContent='The app has stopped. Start it again.'}
 setTimeout(tick,connected?120:1000)}
async function versions(){
 if(!connected){$('versions').replaceChildren();return}
 $('wheel').textContent='Wheel connected';
 try{const r=await fetch('/api/info'),b=await r.json();if(!r.ok||!connected)return;
  if(b.program)$('wheel').textContent=b.program==='stock'?'Connected: stock firmware '+(b.versions.base||''):'Connected: '+b.program+' '+(b.versions.base||'');
  const out=[];for(const [k,name] of [['base','Base'],['display','Screen'],['pedals','Pedals'],['shifter','Shifter']])if(b.versions[k]){
   const t=document.createElement('dt'),d=document.createElement('dd');t.textContent=name;d.textContent=b.versions[k];out.push(t,d)}
  $('versions').replaceChildren(...out)}catch(e){}}
async function force(){
 if(connected)try{const f=(await (await fetch('/api/force')).json()).force;$('forcebox').hidden=!f||!f.kind;
  if(f)$('force').textContent='Strongest push in the last second: '+f.level+'% of what a game can ask for. Direction '+f.direction+'°, strength of the effect '+f.gain+'%, overall '+f.overall+'%. Updates: about '+f.updates+(f.updates>=1020?' or more':'')+'.'}catch(e){}
 setTimeout(force,1000)}
tick();force();
</script></body></html>"""

FIRMWARE_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>OpenVelocity firmware</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
""" + _STYLE + _NAV_STYLE + """ table{border-collapse:collapse;width:100%} td,th{text-align:left;padding:.4rem .6rem .4rem 0;border-bottom:1px solid #2a2e3a;font-weight:normal}
 th{color:#aab0bd} .bar{display:flex;gap:.6rem;flex-wrap:wrap} .problems:empty{display:none} .problems{background:#4a3c14;border-radius:5px;padding:.6rem 1.6rem;margin:0 0 1rem}
 pre{white-space:pre-wrap;margin:0;font:inherit} label{display:block;margin:.6rem 0} .warn{border-color:#7a4a2a}
 dialog{background:#1b1e26;color:inherit;border:1px solid #3a4052;border-radius:10px;padding:1.4rem 1.6rem;width:min(38rem,calc(100vw - 5rem));box-sizing:border-box}
 dialog:focus-visible{outline:none} dialog::backdrop{background:#0008} dialog h2{font-size:1.15rem;color:inherit} dialog .bar{justify-content:flex-end;margin-top:1.2rem}
 button.risk:enabled{background:#8a4a1c;border-color:#c9773a} progress{width:100%;height:10px;accent-color:#5aa56a}
 #log{max-height:14rem;overflow:auto;background:#12141a;border-radius:6px;padding:.7rem 1rem;margin-top:1rem} #log p{margin:0 0 .4rem} #log:empty{display:none} .good{color:#9fd0a8} [hidden]{display:none!important}
</style></head><body><main>
""" + _NAV + """
<h1 id="wheel" role="status">Looking for the wheel…</h1>
<ul class="problems" id="problems"></ul>
<p id="stockfile" hidden><button id="choose">Choose the stock firmware files…</button> <span id="chosen" role="status"></span></p>
<section class="warn"><h2>Wheel, control panel and radio</h2>
 <p id="covers"></p>
 <div class="bar"><button class="main" id="ours">Install OpenVelocity</button><button id="mainonly" hidden>Only on the main chip</button></div>
 <p class="note">You see what it does and what can go wrong first. Nothing is written before you say so.</p>
 <p id="message" role="status"></p>
</section>
<section class="warn"><h2>Back to stock</h2>
 <p>This puts stock on the wheel's main chip. To put stock back everywhere, run Part One of the stock Tuner afterwards: it writes every chip.</p>
 <div class="bar"><button id="stock">Put stock back on the wheel</button></div>
 <p>With stock on the wheel, you can also put stock on the panel and radio and keep ours on the main chip, to find out which one causes a problem.</p>
 <div class="bar" id="panelwork"><button id="chipsstock">Stock on the panel and radio, ours on the wheel</button><button id="radiostock">Stock on the radio, ours on the wheel</button></div>
</section>
<section class="warn"><h2>Pedals</h2>
 <p id="pedals" role="status"></p>
 <ul class="problems" id="pedalproblems"></ul>
 <div id="pedalwork"><p>Our pedals program has never run on real pedals. <strong>It can cost them.</strong> If this computer can't reach it within a minute, it goes back to update mode by itself.</p>
 <div class="bar"><button class="main" id="pedalsours">Install OpenVelocity on the pedals</button><button id="pedalsstock">Put stock back on the pedals</button></div></div>
</section>
<section class="warn"><h2>Our screen design</h2>
 <p>Our own pages for the wheel's screen. They can only be written while the wheel runs stock, and they stay when you install OpenVelocity afterwards. The stock Tuner's Part Two puts the stock pages back.</p>
 <ul class="problems" id="screenproblems"></ul>
 <p id="screen" role="status"></p>
 <div class="bar"><button id="pictures">1. Write our pictures</button><button id="pages">2. Show our pages</button></div>
</section>
<section><h2>Rim</h2><p id="rim" role="status"></p></section>
<section id="happened" hidden><h2>What happened</h2><pre id="progress"></pre></section>
<section><h2>In this firmware file</h2><p id="version"></p>
 <table><thead><tr><th scope="col">Part</th><th scope="col">Size</th><th scope="col">On your wheel</th></tr></thead><tbody id="parts"></tbody></table>
 <p class="note">All of it is our own code. The pedals are done with their own cable, in the box above. The rim keeps stock for now, and works with our programs. The motor program is locked: it may not drive a real motor before someone qualified has checked it on a test rig.</p></section>
<section><h2>If something goes wrong</h2>
 <ul><li><strong>The wheel turns hard or doesn't stop:</strong> pull the adapter. Don't hold the rim.</li>
 <li><strong>The wheel is dark after an install:</strong> hold its power button for one second.</li>
 <li><strong>It stopped halfway:</strong> leave the wheel on and press the same button here again.</li>
 <li><strong>It doesn't start, or Windows doesn't see it:</strong> unplug the adapter and USB for 30 seconds. Hold only View (two squares, not Menu), plug in the adapter, then USB, and hold it 5 more seconds. The rim flashes yellow. Then press Put stock back on the wheel, or open the stock Tuner.</li></ul></section>
</main>
<dialog id="sure" aria-labelledby="suretitle"><h2 id="suretitle"></h2><p id="surewhat"></p><p id="surerisk"></p><ul id="surelist"></ul><p class="note" id="sureafter"></p>
 <div class="bar"><button id="no" autofocus>Cancel</button><button class="risk" id="yes"></button></div></dialog>
<dialog id="work" aria-labelledby="worktitle"><h2 id="worktitle" role="status"></h2><progress id="far" max="1"></progress><p id="workhint"></p><div id="log" aria-live="polite"></div>
 <div class="bar"><button id="close">Close</button></div></dialog>
<script>
""" + _HERE + """const $=id=>document.getElementById(id);
const STATES={'can be installed':'Can be installed','not yet':'Stays stock for now','locked':'Locked, stays stock'};
const own=!!window.saveFile; // in the Windows program. In a browser a command window does the rest
let last=null,asking=false,following=false,job=null,turn=0,logged='';
const panelok=s=>s.wheel.joins;
function buttons(){
 const s=last,w=s&&s.wheel,can=s&&!s.busy&&!s.problems.length&&!asking;
 const known=w&&(w.state==='update mode'||w.state==='running'&&w.program!=='something unknown');
 $('ours').disabled=$('mainonly').disabled=!(can&&known);$('mainonly').hidden=!(s&&panelok(s));$('stock').disabled=!(can&&known&&!(w.state==='running'&&w.program==='stock'&&!w.unfinished));
 $('chipsstock').disabled=$('radiostock').disabled=!(can&&panelok(s));
 const look=can&&w.state==='running'&&w.program==='stock'&&!w.unfinished&&!s.screen.problems.length;
 $('pictures').disabled=!look;$('pages').disabled=!(look&&s.screen.pictures);
 const p=s&&s.pedals,here=p&&(p.state==='update mode'||p.state==='running'&&p.program!=='something unknown');
 const may=s&&!s.busy&&!s.problems.length&&!p.problems.length&&!asking&&here;
 $('pedalsours').disabled=!may;$('pedalsstock').disabled=!(may&&!(p.state==='running'&&p.program==='stock'&&!p.unfinished))}
function show(s){
 last=s;const w=s.wheel;
 $('wheel').textContent=s.busy?'The firmware is being written':w.state==='running'?'The wheel runs '+(w.build||(w.program==='stock'?'stock '+w.version:w.program)):
  w.state==='update mode'?'The wheel is in update mode':w.state==='problem'?w.problem:'No wheel found. Connect it and switch it on';
 $('problems').replaceChildren(...s.problems.map(p=>{const l=document.createElement('li');l.textContent=p;return l}));
 $('covers').textContent=panelok(s)?'Installs our programs on the wheel\\'s main chip, its control panel and its radio, in one go. Afterwards the panel\\'s lights are green for a second at every start.':'Installs our program on the wheel\\'s main chip. The control panel and the radio only join while the wheel runs stock, so to do those too, put stock back on the wheel first.';
 $('stockfile').hidden=!window.chooseStock||![...s.problems,...s.pedals.problems,...s.screen.problems].some(t=>/stock/i.test(t));
 const p=s.pedals,there=p.state==='running'||p.state==='update mode';
 $('pedals').textContent=s.busy?'An update is running':p.state==='running'?'The pedals run '+(p.build||(p.program==='stock'?'stock '+p.version:p.program)):p.state==='update mode'?'The pedals are in update mode':
  p.state==='problem'?p.problem:'To update the pedals, plug their USB cable into this computer instead of the wheel.';
 $('pedalwork').hidden=!there;$('pedalproblems').replaceChildren(...(there?p.problems:[]).map(t=>{const l=document.createElement('li');l.textContent=t;return l}));
 $('screenproblems').replaceChildren(...s.screen.problems.map(t=>{const l=document.createElement('li');l.textContent=t;return l}));
 $('screen').textContent=s.busy?'':w.state!=='running'||w.program!=='stock'?'Put stock back on the wheel first.':s.screen.pictures?'Our pictures are written. If nothing on the wheel\\'s screen changed, go on with step 2.':'Step 1 takes about four minutes, and nothing on the screen may change.';
 const m=s.rim;
 $('rim').textContent=m.state==='running'?'The rim runs '+(m.program==='stock'?'stock '+m.version:m.program)+'. This app only looks at it for now':m.state==='update mode'?'The rim is in update mode: '+m.build:
  m.state==='problem'?m.problem:'It has a USB socket of its own. With its cable in this computer you see its version here. This app only looks at it for now';
 $('happened').hidden=!s.progress.length;$('progress').textContent=s.progress.join('\\n');
 $('version').textContent=s.version||'';
 $('parts').replaceChildren(...s.parts.map(p=>{const r=document.createElement('tr');for(const t of [p.place,(p.bytes/1024).toFixed(1)+' KB',STATES[p.state]||p.state]){const c=document.createElement('td');c.textContent=t;r.append(c)}return r}));
 if(own)follow(s);buttons()}
async function refresh(){
 const mine=turn;
 try{const r=await fetch('/api/firmware'),b=await r.json();if(mine!==turn)throw 0; // asked before the press, so it's old
  if(r.ok)show(b);else{last=null;$('wheel').textContent=b.error;buttons()}
 }catch(e){if(mine===turn){last=null;$('wheel').textContent='The app has stopped. Start it again.';buttons()}}
 setTimeout(refresh,following?500:1500)}
const WHEEL_LIST=['Rim on, hands off, nothing within its reach.','Adapter firmly in. USB cable straight into the PC, no hub.','Close the stock Tuner, also in the tray, and games and Steam.'];
function confirmation(goal,part){ // what the person agrees to
 const ours=goal==='ours',both=last&&panelok(last);
 if(part==='pedals')return{title:ours?'Install OpenVelocity on the pedals?':'Put stock back on the pedals?',yes:ours?'Erase and install':'Erase and put stock back',
  what:ours?"This erases the pedals' program and writes ours.":"This erases the pedals' program and writes the stock one.",
  risk:'It can cost the pedals: there is no backup of their chip.'+(ours?' Our program has never run on real pedals.':" At its first start stock rewrites the pedals' loader, and pedals unplugged at that moment would stay dead."),
  list:['Leave the pedals plugged in until it says Done.','Close the stock Tuner, also in the tray.']};
 if(part==='screen-pictures'||part==='screen-pages'){const one=part==='screen-pictures';return{title:one?'Write our pictures into the screen?':'Show our pages on the screen?',yes:one?'Write the pictures':'Write the pages',
  what:one?'This puts our pictures into a part of the screen\\'s memory that stock leaves free. Nothing on the screen may change yet.':'This replaces the screen\\'s page file with one that has our pages in it.',
  risk:"The screen has never taken our files. It can stay blank or torn until the Tuner's Part Two puts the stock pages back.",
  list:['Leave the wheel on and plugged in until it says Done. It restarts by itself at the end.','Hands off: the wheel turns when it restarts.','Close the stock Tuner, also in the tray, and games and Steam.']}}
 const chips=part==='radio'?'radio':part==='chips'||part==='all'&&both?'control panel and radio':'';
 return{title:ours?'Install OpenVelocity?':'Put stock back'+(chips?' on the '+chips+'?':' on the wheel?'),yes:ours?'Erase and install':'Erase and put stock back',
  what:!chips?"This erases the program of the wheel's main chip and writes "+(ours?'ours.':'the stock one.'):
   ours?"This erases the programs of the wheel's main chip, its control panel and its radio, and writes ours.":'This puts stock on the '+chips+', and ours on the main chip.',
  risk:"It can cost the wheel: there is no backup of its chips, and nobody has tried the rescue on a wheel whose program doesn't start."+(ours&&chips?' Our panel and radio programs have never run on real chips. Twice the wheel refused the radio when we started from OpenVelocity. Starting from stock, as the Tuner does, is our best guess at the cause and has not been tried. If our radio program does not work, nobody has proven that stock can go back on the radio.':''),
  list:WHEEL_LIST}}
function ask(goal,part='wheel'){
 const c=confirmation(goal,part);job={goal,part};$('work').close();
 $('suretitle').textContent=c.title;$('surewhat').textContent=c.what;$('surerisk').textContent=c.risk;$('yes').textContent=c.yes;
 $('surelist').replaceChildren(...c.list.map(t=>{const l=document.createElement('li');l.textContent=t;return l}));
 $('sureafter').textContent=own?'Windows then asks for permission. Everything else happens in this window.':'Windows then asks for permission, and a command window asks you to type a sentence.';
 $('sure').showModal()}
function lines(texts){
 if(texts.join('\\n')===logged)return;logged=texts.join('\\n');
 $('log').replaceChildren(...texts.map(t=>{const p=document.createElement('p');p.textContent=t;p.className=/^STOPPED/.test(t)?'bad':/^Done/.test(t)?'good':'';return p}));$('log').scrollTop=$('log').scrollHeight}
function work(title,hint,part,ended){
 $('worktitle').textContent=title;$('workhint').textContent=hint;$('far').hidden=ended;if(part)$('far').value=part;else $('far').removeAttribute('value');
 $('close').hidden=!ended;if(!$('work').open)$('work').showModal()}
function follow(s){ // the update, in this window
 const c=s.change;
 if(s.busy&&!asking){following=true;lines(s.progress);
  work(c.part?'Writing, '+Math.floor(c.part*100)+'%':'Getting ready',"Leave the cables in and don't switch anything off.",c.part,false)}
 else if(following&&!asking){following=false;lines(s.progress);
  const done=c.code===0;
  work(done?'Done':'Stopped',done?'':s.progress.length?'Read what it says below.':'It ended without saying why. Leave the wheel on and press the same button again.',0,true)}}
async function start(){
 const {goal,part}=job;$('sure').close();asking=true;turn++;buttons();$('message').className='';
 if(own){lines([]);work('Windows asks for permission','Say yes there. The question can hide in the taskbar.',0,false)}
 else $('message').textContent='Look for the Windows question. It can hide in the taskbar.';
 let bad='';
 try{const r=await fetch('/api/firmware',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({goal,part})}),b=await r.json();
  if(!r.ok)bad=b.error}catch(e){bad='The app does not answer.'}
 asking=false;turn++;
 if(!own){$('message').className=bad?'bad':'';$('message').textContent=bad||'The command window is open. Follow it.'}
 else if(bad)work('Nothing was changed',bad,0,true);else{following=true;work('Getting ready','',0,false)}
 buttons()}
$('no').onclick=()=>$('sure').close();$('yes').onclick=start;$('close').onclick=()=>$('work').close();
$('work').oncancel=e=>{if($('close').hidden)e.preventDefault()};$('work').onkeydown=e=>{if(e.key==='Escape'&&$('close').hidden)e.preventDefault()};
$('choose').onclick=async()=>{$('chosen').textContent=await chooseStock()};
$('ours').onclick=()=>ask('ours','all');$('mainonly').onclick=()=>ask('ours');$('stock').onclick=()=>ask('stock');
$('chipsstock').onclick=()=>ask('stock','chips');$('radiostock').onclick=()=>ask('stock','radio');
$('pictures').onclick=()=>ask('ours','screen-pictures');$('pages').onclick=()=>ask('ours','screen-pages');
$('pedalsours').onclick=()=>ask('ours','pedals');$('pedalsstock').onclick=()=>ask('stock','pedals');
buttons();refresh();
</script></body></html>"""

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
 h3{font-size:.95rem;margin:1.1rem 0 .3rem}
 .bind{display:grid;grid-template-columns:1fr 1.3fr 1.3fr auto;gap:.5rem;align-items:center;margin:.4rem 0}
 .bind select{min-width:0;width:100%} details{margin-top:.6rem} summary{cursor:pointer}
 @media(max-width:36rem){.bind{grid-template-columns:1fr 1fr}}
 .note{color:#aab0bd;font-size:.9rem;margin:.6rem 0 0}
 #keep{position:sticky;bottom:0;box-shadow:0 -6px 16px #12141a;margin-bottom:0}
 #message{margin:.6rem 0 0} #message:empty{display:none} .bad{color:#f0a0a0}
 #where{background:#4a3c14;border-radius:5px;padding:.5rem .8rem;margin-bottom:1rem}
""" + _NAV_STYLE + """</style></head><body><main>
""" + _NAV + """
<h1>Wheel settings</h1>
<div id="where">Loading…</div>
<div id="all" hidden>
<section><h2>Profile</h2>
 <div class="bar" id="tabs"></div>
 <p class="note" id="using"></p>
 <div id="sliders"></div>
 <div class="bar"><button id="asstock">Strengths as in stock</button></div>
 <p class="note">Nothing here reaches the wheel before you press Save to wheel. We start at force 25%; stock uses 75%, with spring and damping at 50%. Keep both hands on the rim after raising it.</p>
 <p class="note">Force detail: in hard corners stock passes on only a third of what changes in the game's force. "True to the game" passes on all of it in proportion, with the same strongest force. Light forces get a third weaker, so you may want more Force.</p>
 <p class="note">Force rises gradually after a change, and drops at once.</p>
</section>
<section><h2>Screen</h2><div id="screen"></div></section>
<section><h2>Screen mode</h2>
 <p class="note">Screen mode hands a few controls to the wheel's screen, and games don't see them until you leave it. Leave it the way you opened it, or with Back when there is no change to undo.</p>
 <div id="ways"></div>
</section>
<section><h2>Button binds</h2>
 <p class="note">Without a long press, a bind acts at once and lasts until you let go, which is what push-to-talk needs. With one, a short press counts when you let go.</p>
 <div id="binds"></div>
 <div class="bar"><button id="add">Add a bind</button><span class="note" id="room"></span></div>
</section>
<section><h2>Power button</h2>
 <div class="row"><label for="power">Tap</label><select id="power"></select></div>
 <p class="note">Works like stock unless you give the tap a job. Holding it for 3 seconds always switches the wheel off.</p>
</section>
<section id="keep">
 <div class="bar"><button id="save">Save to wheel</button><button id="undo">Undo changes</button>
 <button id="defaults">Defaults</button><button id="export">Export file</button>
 <button id="import">Import file</button><input type="file" id="file" accept=".json" hidden></div>
 <p id="message" role="status"></p>
</section>
</div></main>
<script>
""" + _HERE + """const $=id=>document.getElementById(id);
const SLIDERS=[['rotation','Rotation',90,2600,10,'°'],['force','Force',0,100,1,'%'],['spring','Center spring',0,100,1,'%'],
 ['damper','Damping',0,100,1,'%'],['smoothing','Smoothing',0,100,1,'%']];
const JOBS=[['previous','Up'],['next','Down'],['less','Less'],['more','More'],['dial_less','Less (dial)'],['dial_more','More (dial)'],
 ['accept','Accept'],['back','Back']];
const WAYS=[['long','Long press','buttons'],['double','Double press','buttons'],['toggle','While a toggle switch is on','toggles']];
const NAMES={none:'Nothing',gear_down:'Gear down paddle',gear_up:'Gear up paddle',rs1_left:'RS1 left',rs1_right:'RS1 right',rs2_left:'RS2 left',rs2_right:'RS2 right',
 up:'D-pad up',right:'D-pad right',down:'D-pad down',left:'D-pad left',e1_left:'E1 left',e1_right:'E1 right',e2_left:'E2 left',e2_right:'E2 right',
 view:'View',menu:'Menu',share:'Share',usual:'Its usual job',volume_up:'Volume up',volume_down:'Volume down',mute:'Mute',play_pause:'Play or pause',next_track:'Next track',previous_track:'Previous track'};
const nameOf=c=>NAMES[c]||(c.startsWith('button_')?'Game button '+c.slice(7):c.toUpperCase());
const KIND='openvelocity-settings';
let wheel=null,draft=null,first=null,choices=null,shown=0,busy=false,connected=true;
const opened=new Set();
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
function pick(groups,value,label,set){ // groups: [title, choices]; a title makes a heading
 const s=document.createElement('select');s.setAttribute('aria-label',label);
 for(const [title,list] of groups){
  const box=title?document.createElement('optgroup'):s;if(title){box.label=title;s.append(box)}
  for(const c of list){const o=document.createElement('option');o.value=c;o.textContent=title==='Spare buttons'?'Spare '+(choices.spare.indexOf(c)+1)+' (button '+c.slice(7)+')':nameOf(c);box.append(o)}}
 s.value=value;s.onchange=()=>set(s.value);return s}
function jobs(usual){
 const game=[];for(let i=1;i<=choices.game_buttons;i++)if(!choices.spare.includes('button_'+i))game.push('button_'+i);
 return [['',usual?['none','usual']:['none']],['Media keys',choices.media],['Spare buttons',choices.spare],['Game buttons',game]]}
function drawWays(){
 $('ways').replaceChildren();
 for(const [way,title,kind] of WAYS){
  const w=draft.ways[way],row=(label,s)=>{const r=document.createElement('div'),l=document.createElement('label');r.className='row';l.textContent=label;l.htmlFor=s.id;r.append(l,s);return r};
  const o=pick([['',['none',...choices[kind]]]],w.opener,title,v=>{ // its old job, if any, goes to nothing
   for(const [j] of JOBS)if(v!=='none'&&w.jobs[j]===v)w.jobs[j]='none';
   const other=way==='long'?'double':'long';if(way!=='toggle'&&v!=='none'&&draft.ways[other].opener===v)draft.ways[other].opener='none';
   w.opener=v;draw();$('w-'+way).focus()});
  o.id='w-'+way;$('ways').append(row(title,o));
  if(w.opener==='none')continue;
  const d=document.createElement('details'),m=document.createElement('summary'),two=document.createElement('div');
  d.open=opened.has(way);d.ontoggle=()=>{d.open?opened.add(way):opened.delete(way)};
  m.textContent='Controls on the screen';two.className='two';d.append(m,two);
  for(const [job,label] of JOBS){
   const s=pick([['',['none',...[...choices.buttons,...choices.dials].filter(c=>c!==w.opener)]]],w.jobs[job],title+': '+label,v=>{
    const old=w.jobs[job]; // a control can only have one job: the other one takes this job's old control
    if(v!=='none')for(const [j] of JOBS)if(j!==job&&w.jobs[j]===v)w.jobs[j]=old;
    w.jobs[job]=v;draw();$('j-'+way+'-'+job).focus()});
   s.id='j-'+way+'-'+job;two.append(row(label,s))}
  $('ways').append(d)}}
const waits=c=>draft.ways.long.opener===c||draft.ways.double.opener===c;
const canHold=c=>choices.buttons.includes(c)&&!waits(c);
const bindable=()=>[...choices.buttons,...choices.dials,...choices.toggles].filter(c=>c!==draft.ways.toggle.opener);
function tidy(){ // a screen control that waits can't have a long press of its own
 draft.binds=draft.binds.filter(b=>b.control!==draft.ways.toggle.opener);
 for(const b of draft.binds){if(!canHold(b.control))b.long_press='none';if(b.long_press==='none'&&b.press==='usual')b.press='none'}}
function drawBinds(){
 $('binds').replaceChildren();
 draft.binds.forEach((b,i)=>{
  const row=document.createElement('div');row.className='bind';
  const free=bindable().filter(c=>c===b.control||!draft.binds.some(x=>x.control===c));
  const redo=(key,k)=>v=>{b[key]=v;draw();$('binds').children[i].children[k].focus()};
  const long=pick(jobs(false),b.long_press,'Long press',v=>{if(b.long_press==='none'&&v!=='none'&&b.press==='none')b.press='usual';redo('long_press',2)(v)});
  long.options[0].textContent='No long press';long.disabled=!canHold(b.control);
  long.title=waits(b.control)?'This control opens the screen, so it has no long press of its own.':'';
  const gone=document.createElement('button');gone.textContent='Remove';gone.setAttribute('aria-label','Remove the bind of '+nameOf(b.control));
  gone.onclick=()=>{draft.binds.splice(i,1);draw();$('add').focus()};
  row.append(pick([['',free]],b.control,'Control',redo('control',0)),pick(jobs(b.long_press!=='none'),b.press,'Press',redo('press',1)),long,gone);
  $('binds').append(row)});
 $('room').textContent=draft.binds.length+' of '+choices.binds+' used';
 $('add').disabled=draft.binds.length>=choices.binds}
function buttons(){
 const d=dirty();if(window.unsaved)unsaved(d);$('save').textContent=d?'Save to wheel (not saved yet)':'Save to wheel';$('save').disabled=!d||busy||!connected;$('undo').disabled=!d||busy;$('defaults').disabled=busy;
 for(const b of $('tabs').querySelectorAll('[data-n]'))b.setAttribute('aria-pressed',+b.dataset.n===shown);
 $('using').textContent=draft.active===shown?'The wheel uses this profile.':'The wheel uses profile '+(draft.active+1)+'.';
 $('use').disabled=draft.active===shown}
function draw(){
 tidy();
 $('tabs').replaceChildren();
 for(let i=0;i<4;i++){const b=document.createElement('button');b.textContent='Profile '+(i+1);b.dataset.n=i;b.onclick=()=>{shown=i;draw()};$('tabs').append(b)}
 const use=document.createElement('button');use.id='use';use.textContent='Use this profile';use.onclick=()=>{draft.active=shown;buttons()};$('tabs').append(use);
 $('sliders').replaceChildren();
 for(const s of SLIDERS)slider($('sliders'),s,()=>draft.profiles[shown][s[0]],v=>{draft.profiles[shown][s[0]]=v});
 const c=document.createElement('div'),cl=document.createElement('label'),cs=document.createElement('select');c.className='row';cl.textContent='Force detail';cl.htmlFor=cs.id='even';
 for(const [v,t] of [[0,'Like stock'],[1,'True to the game']]){const o=document.createElement('option');o.value=v;o.textContent=t;cs.append(o)}
 cs.value=draft.profiles[shown].even;cs.onchange=()=>{draft.profiles[shown].even=+cs.value;buttons()};c.append(cl,cs);$('sliders').append(c);
 $('screen').replaceChildren();
 slider($('screen'),['brightness','Brightness',10,100,10,'%'],()=>draft.brightness,v=>{draft.brightness=v});
 drawWays();drawBinds();
 const p=pick(jobs(false),draft.power_tap,'Tap on the power button',v=>{draft.power_tap=v;buttons()});
 p.options[0].textContent='Like stock';p.id='power';$('power').replaceWith(p);
 buttons()}
async function ask(path,body){
 const r=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
 return {status:r.status,body:await r.json()}}
async function refresh(){
 if(busy)return;
 let got;try{got=await ask('/api/settings')}catch(e){connected=false;$('where').textContent='The companion has stopped.';if(draft)buttons();return}
 if(busy)return;
 connected=got.status===200;
 $('where').textContent=!connected?got.body.error:got.body.simulated?'Simulated wheel with '+got.body.firmware+'. Nothing here reaches a real one.':'Connected: '+got.body.firmware+'.';
 if(!connected){if(draft)buttons();return}
 if(!draft){wheel=got.body.settings;draft=copy(wheel);first=got.body.defaults;choices=got.body.choices;shown=wheel.active;$('all').hidden=false;draw();return}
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
  if(got.status===200){wheel=got.body.settings;draft=copy(wheel);draw();say('Saved. Leave the wheel on for 3 seconds, so that it remembers.')}
  else say(got.status===409?'Not saved.':'Not saved: '+got.body.error,true)
 }catch(e){say('Not saved: the companion does not answer.',true)}
 busy=false;buttons()}
$('save').onclick=save;
$('add').onclick=()=>{
 const c=bindable().find(c=>!draft.binds.some(b=>b.control===c));
 draft.binds.push({control:c,press:choices.spare[0],long_press:'none'});draw();$('binds').lastChild.firstChild.focus()};
$('asstock').onclick=()=>{Object.assign(draft.profiles[shown],{force:75,spring:50,damper:50,smoothing:100,even:0});draw();say('Filled in for this profile. They count once you save.')};
$('undo').onclick=()=>{draft=copy(wheel);draw();say('')};
$('defaults').onclick=()=>{draft=copy(first);draw();say('Defaults filled in. They count once you save.')};
$('export').onclick=()=>{
 const file='openvelocity-settings.json';if(window.saveFile)return saveFile(file,JSON.stringify({format:KIND,settings:draft},null,1)).then(t=>say(t,/^Not/.test(t)));
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify({format:KIND,settings:draft},null,1)],{type:'application/json'}));
 a.download=file;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};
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
