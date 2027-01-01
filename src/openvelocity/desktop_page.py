"""The frame around the app's pages in its own window, and the page of the window that changes firmware."""
from __future__ import annotations

import json

from .companion_page import FIRMWARE_HTML, HOME_HTML, SETTINGS_HTML

PAGES = (("live", "Live", HOME_HTML), ("settings", "Settings", SETTINGS_HTML), ("firmware", "Firmware", FIRMWARE_HTML))

# In each page: no menu of its own, and questions go to the frame instead of a server.
_INSIDE = """<style>nav{display:none!important} body{padding:1.4rem 1.6rem!important} main{max-width:none!important;margin:0!important}
 ::-webkit-scrollbar{width:12px} ::-webkit-scrollbar-thumb{background:#343a4a;border-radius:6px;border:3px solid #12141a}
 ::-webkit-scrollbar-track{background:transparent}</style>
<script>
const fetch=async(path,o)=>{const r=await parent.ask(name,path,o&&o.body);return{ok:r.status<300,status:r.status,json:async()=>r.body}};
window.saveFile=(n,t)=>parent.pywebview.api.save_file(n,t);window.chooseStock=()=>parent.pywebview.api.choose_stock();
window.unsaved=yes=>parent.pywebview&&parent.pywebview.api.unsaved(yes);
</script></head>"""

WHEEL = """<svg viewBox="0 0 64 64" width="34" height="34" aria-hidden="true"><circle cx="32" cy="32" r="25" fill="none" stroke="#5aa56a" stroke-width="7"/>
<path d="M9 30h46M32 32v23" stroke="#5aa56a" stroke-width="7"/><circle cx="32" cy="32" r="8" fill="#e8eaed"/></svg>"""


def _text(value: object) -> str:
    return json.dumps(value).replace("</", "<\\/")


def app_html() -> str:
    pages = {key: html.replace("</head>", _INSIDE, 1) for key, _, html in PAGES}
    tabs = "".join(f'<button data-page="{key}">{title}</button>' for key, title, _ in PAGES)
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>OpenVelocity</title><style>
 html,body{height:100%;margin:0;overflow:hidden;background:#12141a;color:#e8eaed;font:15px/1.45 'Segoe UI Variable Text','Segoe UI',system-ui,sans-serif}
 body{display:grid;grid-template-columns:200px 1fr} aside{background:#0d0f14;border-right:1px solid #232733;display:flex;flex-direction:column;padding:16px 12px;gap:4px;user-select:none}
 header{display:flex;align-items:center;gap:10px;font-weight:600;font-size:16px;padding:0 6px 18px}
 aside button{all:unset;padding:9px 12px;border-radius:6px;cursor:pointer;color:#c9d0dc} aside button:hover{background:#1b1e26}
 aside button[aria-current]{background:#2f6b40;color:#fff} aside button:focus-visible{outline:2px solid #9fd0a8}
 footer{margin-top:auto;padding:10px 12px;font-size:13px;color:#aab0bd;display:grid;grid-template-columns:12px 1fr;gap:8px}
 #dot{width:9px;height:9px;border-radius:50%;background:#6b7180;margin-top:5px} #dot.on{background:#5aa56a}
 #pages{position:relative} iframe{position:absolute;inset:0;width:100%;height:100%;border:0;visibility:hidden} iframe.on{visibility:visible}
</style></head><body><aside><header>""" + WHEEL + "OpenVelocity</header>" + tabs + """
<footer><span id="dot"></span><span id="wheel" role="status">Looking for the wheel</span></footer></aside><div id="pages"></div><script>
const PAGES=""" + _text(pages) + """;
let shown='';const waiting=[];
const ready=new Promise(go=>{if(window.pywebview&&pywebview.api&&pywebview.api.call)go();else addEventListener('pywebviewready',go)});
window.ask=async(page,path,body)=>{ // a page nobody looks at asks nothing; Live goes on, for the line at the bottom
 if(!body&&page!=='live')while(page!==shown)await new Promise(go=>waiting.push(go));
 await ready;return pywebview.api.call(path,body??null)};
function show(page){shown=page;
 for(const f of document.querySelectorAll('iframe'))f.classList.toggle('on',f.name===page);
 for(const b of document.querySelectorAll('[data-page]'))b.dataset.page===page?b.setAttribute('aria-current','page'):b.removeAttribute('aria-current');
 waiting.splice(0).forEach(go=>go())}
for(const [name,html] of Object.entries(PAGES)){const f=document.createElement('iframe');f.name=name;f.title=name;f.srcdoc=html;document.getElementById('pages').append(f)}
for(const b of document.querySelectorAll('[data-page]'))b.onclick=()=>show(b.dataset.page);
addEventListener('keydown',e=>{const n=e.ctrlKey&&+e.key;if(n>=1&&n<=3)show(Object.keys(PAGES)[n-1])});
const inLive=()=>{const d=frames['live'].document;return d&&d.getElementById('wheel')};
setInterval(()=>{const t=inLive();if(!t)return;document.getElementById('wheel').textContent=t.textContent;
 document.getElementById('dot').className=/^(Connected|Wheel connected)/.test(t.textContent)?'on':''},500);
window.told=()=>Object.keys(PAGES).map(n=>frames[n].document.body.innerText.length);
show('live');
</script></body></html>"""


CHANGE_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>OpenVelocity update</title><style>
 html,body{height:100%;margin:0;background:#12141a;color:#e8eaed;font:15px/1.5 'Segoe UI Variable Text','Segoe UI',system-ui,sans-serif}
 body{display:flex;flex-direction:column;box-sizing:border-box;padding:22px 26px;gap:14px} h1{font-size:20px;margin:0;font-weight:600}
 #log{flex:1;overflow:auto;background:#1b1e26;border:1px solid #2a2e3a;border-radius:8px;padding:12px 16px} #log p{margin:0 0 8px;white-space:pre-wrap}
 #log p.bad{color:#f0a0a0} #log p.good{color:#9fd0a8} progress{width:100%;height:10px;accent-color:#5aa56a} [hidden]{display:none!important}
 form{display:grid;gap:8px} .line{display:flex;gap:10px} input{flex:1;background:#242835;color:inherit;border:1px solid #4a5268;border-radius:6px;padding:9px 12px;font:inherit}
 button{background:#242835;color:inherit;border:1px solid #3a4052;border-radius:6px;padding:9px 18px;font:inherit;cursor:pointer} button.main:enabled{background:#2f6b40;border-color:#5aa56a}
 button:disabled{opacity:.45;cursor:default} #stay{background:#4a3c14;border-radius:6px;padding:8px 12px} code{background:#242835;border-radius:4px;padding:2px 7px;font-size:15px;user-select:none}
 :focus-visible{outline:2px solid #9fd0a8;outline-offset:2px}
</style></head><body>
<h1 id="title" role="status">Getting ready…</h1><progress id="bar" max="1" value="0" hidden></progress>
<p id="stay" hidden>The update is running, so this window stays open. Leave the cables in.</p>
<div id="log" aria-live="polite"></div>
<form id="form" hidden><label for="typed">To go on, type <code id="wanted"></code></label>
 <div class="line"><input id="typed" autocomplete="off" spellcheck="false"><button class="main" id="go" disabled>Write</button><button type="button" id="no">Cancel</button></div></form>
<script>
const $=id=>document.getElementById(id);let count=0,asked=false,wanted='';
const plain=t=>t.replace(/\\s+/g,' ').trim();
$('typed').oninput=()=>{$('go').disabled=plain($('typed').value)!==wanted};$('typed').onpaste=e=>e.preventDefault();
$('form').onsubmit=e=>{e.preventDefault();pywebview.api.type($('typed').value);$('form').hidden=true};
$('no').onclick=()=>{pywebview.api.type('');$('form').hidden=true};
async function tick(){
 const s=await pywebview.api.state();
 for(const t of s.lines.slice(count)){const p=document.createElement('p');p.textContent=t;p.className=/^STOPPED/.test(t)?'bad':/^Done/.test(t)?'good':'';$('log').append(p);p.scrollIntoView()}
 count=s.lines.length;$('stay').hidden=!s.stay;
 if(s.question&&!asked){asked=true;wanted=(s.question.match(/"(.*)"/)||['',''])[1];$('wanted').textContent=wanted;$('form').hidden=false;$('typed').focus()}
 $('bar').hidden=!s.part||s.code!==null;$('bar').value=s.part;
 $('title').textContent=s.code!==null?(s.lines.some(t=>/^Done/.test(t))?'Done':s.code?'Stopped':'Nothing was changed'):s.part?'Writing. Leave the cables in ('+Math.floor(s.part*100)+'%)':s.question?'Read this first':'Getting ready…';
 if(s.code===null)setTimeout(tick,200);else $('form').hidden=true}
if(window.pywebview&&pywebview.api&&pywebview.api.state)tick();else addEventListener('pywebviewready',tick);
</script></body></html>"""
