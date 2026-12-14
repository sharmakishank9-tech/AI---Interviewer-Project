
const el=id=>document.getElementById(id);let session=null,busy=false,voice=null;
function controls(){
 const locked=busy||!!voice?.active;
 ['resume-file','jd-file','start','load','history'].forEach(id=>el(id).disabled=locked);
 el('send').disabled=locked||!session||session.status!=='active';
 el('answer').disabled=el('send').disabled||!!session?.pending_turn;el('send').textContent=session?.pending_turn?'Retry saved answer':'Send answer';el('export').disabled=busy||!session;
 voice?.controls(busy);
}
function bubble(role,text){const box=document.createElement('article');box.className=role;const title=document.createElement('strong');title.textContent=role==='user'?'YOU':'INTERVIEWER';const content=document.createElement('div');content.textContent=text;box.append(title,content);el('messages').append(box);box.scrollIntoView({block:'nearest'});return content;}
function render(){el('messages').replaceChildren();session.messages.forEach(m=>{const content=bubble(m.role,m.content);if(m.category){const note=document.createElement('small');note.textContent=`${m.category.toUpperCase()} ? ${m.kind==='hypothetical'?'Hypothetical scenario':'Based on supplied evidence'}`;content.parentElement.append(note);}if(m.sources?.length){const details=document.createElement('details');const summary=document.createElement('summary');summary.textContent='View source excerpts';details.append(summary);m.sources.forEach(source=>{const p=document.createElement('p');p.textContent=`${source.id}: ${source.text}`;details.append(p);});content.parentElement.append(details);}});el('title').textContent=session.role;el('status').textContent=session.status==='completed'?'Interview complete. Your review record is ready.':`Question ${session.question_count} of ${session.question_limit}`;localStorage.setItem('liveInterviewId',session.id);if(session.pending_turn){el('answer').value=session.pending_turn.answer;el('text-fallback').open=true;el('status').textContent='Answer saved. Retry to prepare the next question.';}controls();}
async function api(url,options){const r=await fetch(url,options);const d=await r.json();if(!r.ok)throw Error(d.error||'Request failed');return d;}
async function history(){const rows=await api('/api/sessions');el('history').replaceChildren(new Option('Choose an interview',''));rows.forEach(s=>el('history').add(new Option(`${s.role} — ${s.status}`,s.id)));}
function documentLimit(target,limit){const field=el(target);field.setCustomValidity(field.value.length>limit?`Shorten this text to ${limit} characters before starting.`:'');}
async function importDocument(input,target,kind,status,limit){
 const file=el(input).files[0];if(!file)return;
 if(file.size>10*1024*1024){el(status).textContent='File exceeds 10 MB. Previous text unchanged.';el(input).value='';return;}
 busy=true;controls();el(status).textContent='Extracting document text...';
 try{const data=await api(`/api/documents/extract?kind=${kind}&filename=${encodeURIComponent(file.name)}`,{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:file});el(target).value=data.text;documentLimit(target,limit);el(status).textContent=`${file.name}: ${data.characters} characters imported. Review the text below. ${data.warnings.join(' ')}`;}
 catch(error){el(status).textContent=`${error.message}. Previous text unchanged.`;el(input).value='';}
 finally{busy=false;controls();}
}
el('resume-file').onchange=()=>importDocument('resume-file','resume','resume','resume-import',8000);
el('jd-file').onchange=()=>importDocument('jd-file','description','job_description','jd-import',4000);
el('resume').oninput=()=>documentLimit('resume',8000);
el('description').oninput=()=>documentLimit('description',4000);
el('setup').onsubmit=async event=>{event.preventDefault();busy=true;controls();try{session=await api('/api/sessions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({role:el('role').value,experience:el('experience').value,job_description:el('description').value,resume:el('resume').value,question_limit:Number(el('limit').value),model:el('model').value})});el('answer').value='';render();await history();}catch(error){el('status').textContent=error.message;}finally{busy=false;controls();}};
async function submitAnswer(answer){
 answer=answer.trim();if(!answer||busy)return false;
 const previousMessageCount=session.messages.length;
 const key=`turnRequest:${session.id}:${session.question_count}`;
 const requestId=session.pending_turn?.request_id||localStorage.getItem(key)||crypto.randomUUID();
 localStorage.setItem(key,requestId);
 const payload={answer,request_id:requestId,turn_id:session.question_count,version:session.version||0};
 busy=true;controls();bubble('user',answer);const response=bubble('assistant','');
 el('status').textContent='Checking sources and preparing the next question...';let completed=false;
 try{
  const r=await fetch(`/api/sessions/${session.id}/answer`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  if(!r.ok)throw Error((await r.json()).error);
  const reader=r.body.getReader(),decoder=new TextDecoder();let buffer='';
  function consume(line){if(!line.trim())return;const item=JSON.parse(line);if(item.type==='accepted'){session=item.session;el('status').textContent='Answer saved. Preparing the next question...';}else if(item.type==='delta')response.textContent+=item.text;else if(item.type==='done'){session=item.session;completed=true;}else if(item.type==='error')throw Error(item.error);}
  while(true){const {value,done}=await reader.read();buffer+=decoder.decode(value,{stream:!done});let index;while((index=buffer.indexOf('\n'))>=0){consume(buffer.slice(0,index));buffer=buffer.slice(index+1);}if(done){consume(buffer);break;}}
  if(!completed)throw Error('The response ended early. Please retry.');
  localStorage.removeItem(key);el('answer').value='';render();
  try{await history();}catch{el('status').textContent='Answer saved. Saved-interview list could not refresh.';}
  return true;
 }catch(error){
  try{
   session=await api(`/api/sessions/${session.id}`);render();
   if(session.messages.length===previousMessageCount+2&&session.messages[previousMessageCount]?.role==='user'&&session.messages[previousMessageCount]?.content===answer){
    localStorage.removeItem(key);el('answer').value='';return true;
   }
  }catch{}
  el('status').textContent=`${error.message} Your answer transcript is retained.`;return false;
 }finally{busy=false;controls();}
}
el('reply').onsubmit=async event=>{event.preventDefault();await submitAnswer(el('answer').value);};
voice=new InterviewVoice({getSession:()=>session,submitAnswer,onChange:controls,onTranscript:text=>{el('answer').value=text;}});
voice.check();

el('load').onclick=async()=>{if(!el('history').value)return;try{session=await api(`/api/sessions/${el('history').value}`);el('answer').value='';render();}catch(error){el('status').textContent=error.message;}};
el('export').onclick=async()=>{try{const data=await api(`/api/sessions/${session.id}/report`);const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=`interview-${session.id}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(error){el('status').textContent=error.message;}};
(async()=>{try{await history();const id=new URLSearchParams(location.search).get('session')||localStorage.getItem('liveInterviewId');if(id){session=await api(`/api/sessions/${encodeURIComponent(id)}`);render();}}catch(error){el('status').textContent=error.message;}})();
