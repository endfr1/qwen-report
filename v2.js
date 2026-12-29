'use strict';
function setupSuite(){
  const tasks={
    General:'Arithmetic, extraction, sorting, logic, code tracing and aggregation.',
    Math:'Discounts, means, equations, fractions, distance and counting.',
    Programming:'Slicing, SQL, loops, mutation, mapping and FIFO queues.'
  };
  $('suite').onchange=()=>$('tasks').textContent=tasks[$('suite').value];
  $('suite').onchange();
  $('preset').onclick=()=>{
    const matches=[4,9,27].map(n=>installed.findIndex(m=>m.toLowerCase().includes('qwen') &&
        new RegExp('(^|[^0-9])'+n+'b(?![a-z0-9])','i').test(m) && !m.includes('draft')));
    const missing=[4,9,27].filter((n,i)=>matches[i]<0);
    $('missing').textContent=missing.length?' Missing '+missing.join('B, ')+'B':'';
    document.querySelectorAll('dialog input').forEach((el,i)=>el.checked=matches.includes(i));
  };
}
function theme(dark){
  document.documentElement.classList.toggle('dark',dark);
  $('theme').setAttribute('aria-pressed',dark);
  $('theme').textContent=dark?'☀ Light':'☾ Dark';
  localStorage.setItem('qwen-theme',dark?'dark':'light');
}
theme(localStorage.getItem('qwen-theme')==='dark');
$('theme').onclick=()=>theme(!document.documentElement.classList.contains('dark'));
const sensors=['cpu','gpu','ram','vram'];
function reading(h,k){
  if(h[k]==null)return 'N/A';
  return h[k+'_total']?(h[k]/1024).toFixed(1)+' / '+(h[k+'_total']/1024).toFixed(1)+' GiB':h[k]+'%';
}
async function hardware(){
  try{
    const h=await api('/hardware');
    const panel=$('hardware');
    if(!panel.querySelector('.bar')){
      panel.innerHTML='<small>Live system</small>'+sensors.map(k=>
        '<div><div class="row"><b>'+k.toUpperCase()+'</b><span></span></div><div class="bar"><div></div></div></div>'
      ).join('');
    }
    sensors.forEach((k,i)=>{
      const n=100*(h[k]||0)/(h[k+'_total']||100);
      const cell=panel.children[i+1];
      cell.querySelector('span').textContent=reading(h,k);
      cell.querySelector('.bar div').style.width=Math.max(0,Math.min(100,n))+'%';
    });
  }catch{$('hardware').textContent='Hardware monitor unavailable'}
  setTimeout(hardware,2000);
}
hardware();
function comparison(s){
  const peaks=sensors.map(k=>Math.max(-1,...(s.samples||[]).map(x=>x[k]??-1)));
  const note=peaks.map((p,i)=>sensors[i].toUpperCase()+' '+(p<0?'N/A':i<2?p+'%':(p/1024).toFixed(1)+' GiB'));
  return '<article class="compare"><h2>Model comparison</h2><p>System peaks during this run · '+note.join(' &nbsp; / &nbsp; ')+'</p>'+
    table(['Model','Engine','Checks','Median tok/s','Median time','Truncated'],s.config.models.map((m,i)=>{
      const r=s.rows.filter(x=>x.model===m);
      return '<tr><td>'+dot(i)+esc(m.replace('LM Studio / ',''))+'</td><td>'+(m.startsWith('LM Studio / ')?'LM Studio':'Ollama')+'</td><td>'+r.filter(x=>x.passed).length+' / '+r.length+'</td><td>'+fmt(median(r))+'</td><td>'+fmt(median(r,'seconds'))+' s</td><td>'+r.filter(x=>x.done_reason==='length').length+'</td></tr>';
    }))+'</article>';
}
function publication(s){
  const models=s.config.models;
  return '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Qwen Report · '+esc(date(s))+'</title><style>'+
    'body{font:15px system-ui;color:#182139;margin:4% auto;max-width:940px;padding:2%}header{background:#172534;color:white;padding:30px;border-radius:3px;border-left:9px solid #ff6236}h1{font-size:32px;margin:12px 0}small{letter-spacing:2px;color:#ffad8c}svg{width:100%;fill:#505878;font-size:11px}table{border-collapse:collapse;font-size:13px;width:100%}td,th{text-align:left;border-bottom:1px solid #ddd;padding:10px 4px}.table{overflow:auto}.dot{display:inline-block;border-radius:50%;background:currentColor;width:9px;height:9px;margin-right:6px}p,footer{color:#525b74;font-size:13px;line-height:1.7}.legend{display:flex;flex-wrap:wrap;gap:15px;font-size:13px}article{break-inside:avoid}footer{margin-top:32px} @media print{body{margin:0;print-color-adjust:exact}header{color:#191735;background:white;padding:10px}svg{max-height:240px}}'+
    '</style><header><small>QWEN REPORT / 2.1</small><h1>'+esc(s.config.suite||'General')+' · '+pct(s.rows)+'% exact matches</h1>'+esc(date(s))+' · '+s.status+' · '+s.rows.length+' responses · '+s.config.limit+' token limit</header><h2>Generation speed</h2><p>Median output tokens per second</p><div class="legend">'+models.map((m,i)=>'<span>'+dot(i)+esc(m)+'</span>').join('')+'</div>'+chart(s.rows,models)+comparison(s)+
    '<footer>Each task uses a strict JSON check. Results cover only these prompts and this machine. Engine, cache, model version and settings affect speed. Ollama context setting: '+Number(s.config.context)+'. LM Studio uses its loaded context. Hardware peaks are sampled system totals.</footer></html>';
}
$('share').onclick=()=>{
  const s=current();
  modal('<h2>Share report</h2><p>The HTML file includes model names, run settings and charts. Prompts and answers stay on this computer. To save a PDF, open the file and choose Print.</p><button class="primary" id="download">Download HTML</button>');
  $('download').onclick=()=>{
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([publication(s)],{type:'text/html;charset=utf-8'}));
    a.download='qwen-summary-'+s.id+'.html';a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),2000);
    $('modal').close();
  };
};
