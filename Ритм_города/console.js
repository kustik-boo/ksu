const $=id=>document.getElementById(id),log=[];
$('mode').textContent=location.protocol==='file:'?'Сначала запустите server.py и откройте адрес из README. file:// не является HTTP-режимом.':'HTTP-режим. Запросы видны в DevTools → Network.';
async function request(reset=false){
 const method=reset?'POST':$('method').value,path=reset?'/api/reset':$('path').value;
 const headers={'Content-Type':'application/json','X-Build':$('build').value};
 if(!reset&&$('version').value)headers['If-Match']=$('version').value;
 if(!reset&&$('key').value)headers['Idempotency-Key']=$('key').value;
 const body=method==='GET'?undefined:(reset?'{}':$('body').value);
 const item={n:log.length+1,time:new Date().toISOString(),method,path,headers,body,expected:reset?'Начальные данные, пустой аудит':$('expect').value};
 try{const r=await fetch(path,{method,headers,body});item.status=r.status;item.contentType=r.headers.get('content-type');item.response=await r.text();}catch(e){item.transportError=String(e)}
 log.push(item);$('response').textContent=JSON.stringify(item,null,2);const li=document.createElement('li');li.textContent=`#${item.n} ${headers['X-Build']} ${method} ${path} → ${item.status??'NETWORK ERROR'} · ${item.expected}`;$('log').append(li);
}
$('send').onclick=()=>request();$('reset').onclick=()=>request(true);$('export').onclick=()=>{const a=document.createElement('a'),u=URL.createObjectURL(new Blob([JSON.stringify(log,null,2)],{type:'application/json'}));a.href=u;a.download='festival-evidence.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)};
