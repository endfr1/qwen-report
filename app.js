'use strict';
const $ = id => document.getElementById(id);
const esc = s => String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const colors=['#7052ef','#13b8a3','#ec9052','#4987e9'];
const pct = rows => rows.length ? Math.round(100*rows.filter(r=>r.passed).length/rows.length) : 0;
const dot = i => '<i class="dot" style="color:'+colors[i]+'"></i>';
const date = s => new Date(s.date).toLocaleString('en-GB',{day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'});
let sessions=[],state={},installed=[],selected='',historyMode=false,filter='',last='',error='';
const current=()=>sessions.find(s=>s.id===selected)||sessions[0];
function median(rows,key='tokens_per_second'){
  const a=rows.map(r=>r[key]).filter(Number.isFinite).sort((a,b)=>a-b);
  return a.length ? (a[Math.floor(a.length/2)]+a[Math.floor((a.length-1)/2)])/2 : null;
}
const fmt = n => n==null?'—':n.toFixed(1);
function modal(html){$('body').innerHTML=html;$('modal').showModal()}
document.querySelector('.close').onclick=()=>$('modal').close();
async function api(url,data){
  const res=await fetch(url,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{});
  const json=await res.json();
  if(!res.ok)throw Error(json.error||'Request failed');
  return json;
}
async function connect(){
  try{installed=(await api('/models')).models}catch{installed=[]}
  $('connect').className=installed.length?'ok':'';
  $('connect').textContent=installed.length?installed.length+' local models':'Check servers';
}
$('connect').onclick=connect;
$('new').onclick=async()=>{
  await connect();
  if(!installed.length){
    modal('<h2>No local models</h2><p>Start Ollama or the LM Studio local server and install a chat model.</p><button id="retry">Check again</button>');
    $('retry').onclick=()=>$('new').click();return;
  }
  function select(id,values,defaultValue){
    return '<select id="'+id+'">'+values.map(n=>'<option '+(n===defaultValue?'selected':'')+'>'+n+'</option>').join('')+'</select>';
  }
  modal('<h2>New benchmark</h2><p>Six tasks per model. Ollama runs first, then LM Studio.</p><h3>Models · up to 4</h3>'+
    installed.map((m,i)=>'<label><input type="checkbox" value="'+i+'" '+(i===0?'checked':'')+'> '+esc(m)+'</label>').join('')+
    '<h3>Test suite</h3><select id="suite"><option>General</option><option>Math</option><option>Programming</option></select><p id="tasks"></p><button id="preset">Select 4B + 9B + 27B</button><span id="missing"></span>'+
    '<div class="pair"><h3>Repeats'+select('repeat',[1,2,3,4,5],2)+'</h3><h3>Context'+select('ctx',[2048,4096,8192],4096)+'</h3><h3>Token limit'+select('limit',[64,128,256],128)+'</h3></div>'+
    '<p>Seed 42 · Temperature 0 · Strict JSON checks. Context applies to Ollama. Set LM Studio context before loading. Large models may need substantial RAM.</p><div id="err"></div><button class="primary" id="start">Start benchmark</button>');
  setupSuite();
  $('start').onclick=async()=>{
    $('start').disabled=true;
    try{
      const models=[...document.querySelectorAll('dialog input:checked')].map(el=>installed[+el.value]);
      await api('/run',{models,suite:$('suite').value,repeats:+$('repeat').value,context:+$('ctx').value,limit:+$('limit').value});
      selected='';filter='';historyMode=false;last='';$('modal').close();await refresh();
    }catch(e){$('err').textContent=e.message;$('start').disabled=false}
  };
};
const paths=['M3 17a10 10 0 1 1 18 0M12 14l5-6','M4 12l5 5L20 6','M12 6v6l4 2M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0','M4 5h16v5H4zM4 14h16v5H4z'];
function metric(i,label,value,caption){
  return '<article class="metric"><div><svg viewBox="0 0 24 24" style="background:'+colors[i]+'18"><path d="'+paths[i]+'" fill="none" stroke="'+colors[i]+'" stroke-width="2" stroke-linecap="round"/></svg>'+label+'</div><b>'+value+'</b><span class="sub">'+caption+'</span></article>';
}
function chart(rows,models){
  const tasks=[...new Set(rows.map(r=>r.case))];
  const max=Math.max(10,Math.ceil(Math.max(...rows.map(r=>r.tokens_per_second||0))/10)*10);
  let svg='<svg class="chart" role="img" aria-label="Median tokens per second by task and model" viewBox="0 0 650 220">';
  for(let i=0;i<=4;i++){
    const y=186-i*42;
    svg+='<path stroke="#e8e9f2" stroke-dasharray="4 3" d="M38 '+y+'H646"/><text x="30" y="'+(y+4)+'" text-anchor="end">'+(i*max/4)+'</text>';
  }
  tasks.forEach((task,j)=>{
    const x=40+(j+.5)*600/tasks.length,step=Math.min(26,76/models.length);
    svg+='<text x="'+x+'" y="208" text-anchor="middle">'+esc(task)+'</text>';
    models.forEach((model,i)=>{
      const v=median(rows.filter(r=>r.case===task&&r.model===model));
      if(v==null)return;
      const h=v/max*168;
      svg+='<rect x="'+(x+(i-models.length/2)*step+2)+'" y="'+(186-h)+'" width="'+(step-4)+'" height="'+h+'" fill="'+colors[i]+'" rx="4"><title>'+esc(model)+' · '+fmt(v)+' tok/s</title></rect>';
    });
  });
  return svg+'</svg>';
}
function table(head,lines){
  return '<div class="table"><table><thead><tr>'+head.map(v=>'<th>'+v+'</th>').join('')+'</tr></thead><tbody>'+lines.join('')+'</tbody></table></div>';
}
function detail(r){
  modal('<small>RESPONSE INSPECTOR</small><h2>'+esc(r.case)+'</h2><p>'+esc(r.model)+' · Repeat '+r.iteration+' · '+r.seconds+'s · '+esc(r.done_reason)+'</p><h3>Prompt</h3><p>'+esc(r.prompt)+'</p><h3>Expected JSON</h3><pre>'+esc(JSON.stringify(r.expected))+'</pre><h3>Model output</h3><pre>'+esc(r.answer||'(empty)')+'</pre><p>Object key order and whitespace are ignored. Extra prose, invalid JSON and length stops fail the check.</p>');
}
function render(){
  const s=current(),v=$('view');
  $('home').className=historyMode?'':'active';$('hist').className=historyMode?'active':'';
  document.querySelector('h1').textContent=historyMode?'Run history':'Benchmark overview';
  $('share').disabled=!s||!s.rows.length||historyMode||s.status==='Running';
  $('export').disabled=!s||historyMode;
  $('new').disabled=state.running;
  $('notice').innerHTML=state.running?'<div class="row">'+esc(state.label||'Starting')+' · '+state.done+' / '+state.total+'<button id="stop">Stop after task</button></div><progress value="'+state.done+'" max="'+state.total+'"></progress>':esc(error||state.error||'');
  if($('stop'))$('stop').onclick=async()=>{await api('/stop',{});$('stop').textContent='Stopping…'};
  if(!s){v.innerHTML='<article class="empty"><h2>'+(state.running?'Measuring first response…':'Run your first comparison')+'</h2><p>Choose installed Ollama models in New benchmark. Results stay on this device.</p></article>';return}
  if(historyMode){
    v.innerHTML='<article>'+table(['Started','Suite','Models','Context','Checks','Status',''],sessions.map((a,i)=>'<tr data-i="'+i+'"><td>'+date(a)+'</td><td>'+esc(a.config.suite||'General')+'</td><td>'+a.config.models.map(esc).join(' · ')+'</td><td>'+a.config.context+'</td><td>'+a.rows.length+'</td><td>'+a.status+'</td><td><button>Open →</button></td></tr>'))+'</article>';
    v.querySelectorAll('tr[data-i]').forEach(el=>el.onclick=()=>{selected=sessions[el.dataset.i].id;filter='';historyMode=false;render()});return;
  }
  const rows=s.rows,models=s.config.models,passed=rows.filter(r=>r.passed).length;
  let html='<div class="sub">'+date(s)+' &nbsp; · &nbsp; '+s.status+' &nbsp; · &nbsp; '+esc(s.config.suite||'General')+' &nbsp; · &nbsp; '+models.length+' models &nbsp; · &nbsp; '+s.config.context+' requested context &nbsp; · &nbsp; '+s.config.limit+' token limit</div>';
  if(s.error)html+='<p>'+esc(s.error)+'</p>';
  if(!rows.length){v.innerHTML=html;return}
  html+='<div class="stats">'+metric(0,'Throughput',fmt(median(rows)),'Median tokens / second')+metric(1,'Pass rate',pct(rows)+'%',passed+' of '+rows.length+' exact matches')+metric(2,'Response time',median(rows,'seconds').toFixed(2)+' s','Median end-to-end time')+metric(3,'Generated tokens',rows.reduce((a,r)=>a+r.generated_tokens,0).toLocaleString('en-US'),rows.length+' responses')+'</div>';
  html+='<div class="charts"><article><h2>Generation speed</h2><p>Median tokens per second by task</p><div class="legend">'+models.map((m,i)=>'<span>'+dot(i)+esc(m)+'</span>').join('')+'</div><div class="table">'+chart(rows,models)+'</div></article>';
  html+='<article><h2>Answer quality</h2><p>Strict JSON checks across all tasks</p><div class="ring" style="background:conic-gradient(#14b59f '+pct(rows)+'%,#eef0f6 0)"><div><b>'+passed+'/'+rows.length+'</b>passed</div></div>';
  models.forEach((m,i)=>{
    const subset=rows.filter(r=>r.model===m),p=pct(subset);
    html+='<div class="row model"><span>'+dot(i)+esc(m)+'</span><b>'+(subset.length?p+'%':'—')+'</b></div><div class="bar"><div style="width:'+p+'%;background:'+colors[i]+'"></div></div>';
  });
  html+='</article></div>'+comparison(s)+'<article><div class="row"><h2>Task results</h2><select aria-label="Filter by model" id="filter"><option value="">All models</option>'+models.map(m=>'<option '+(m===filter?'selected':'')+'>'+esc(m)+'</option>').join('')+'</select></div>';
  html+=table(['Task','Model','Repeat','Tokens/s','Time','Check',''],rows.map((r,i)=>filter&&r.model!==filter?'':'<tr data-i="'+i+'"><td>'+esc(r.case)+'</td><td>'+dot(models.indexOf(r.model))+esc(r.model)+'</td><td>'+r.iteration+'</td><td>'+fmt(r.tokens_per_second)+'</td><td>'+r.seconds+' s</td><td>'+(r.passed?'<span class="pass">Pass</span>':'<span class="fail">Fail</span>')+'</td><td><button>Inspect →</button></td></tr>'));
  v.innerHTML=html+'</article>';
  $('filter').onchange=e=>{filter=e.target.value;render()};
  v.querySelectorAll('tr[data-i]').forEach(el=>el.onclick=()=>detail(rows[el.dataset.i]));
}
$('hist').onclick=()=>{historyMode=true;render()};
$('home').onclick=()=>{historyMode=false;selected='';filter='';render()};
$('export').onclick=()=>{
  const a=document.createElement('a'),s=current();
  a.href=URL.createObjectURL(new Blob([JSON.stringify(s,null,2)],{type:'application/json'}));
  a.download='benchmark-'+s.id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
};
async function refresh(){
  try{
    const result=await api('/state');
    state=result.state;sessions=result.sessions;error='';
    const hash=JSON.stringify([state,sessions[0]?.id,sessions[0]?.status,sessions[0]?.rows.length]);
    if(last!==hash){last=hash;render()}
  }catch(e){error='Local server unavailable. Restart app.py and refresh.';last='';$('notice').textContent=error}
}
async function poll(){await refresh();setTimeout(poll,state.running?900:6000)}
window.addEventListener("DOMContentLoaded",()=>{connect();poll()});
