const el = id => document.getElementById(id);
let session = null, busy = false, voice = null, studio = false, openedAt = 0, micTest = null;
const docs = {
  resume: {prefix:'resume', kind:'resume', label:'Candidate résumé'},
  description: {prefix:'jd', kind:'job_description', label:'Job description'}
};

function controls() {
  const locked = busy || !!voice?.active || !!micTest;
  for (const id of ['resume-file','jd-file','start','load','history','sessions','new','another','edit-resume','edit-description']) {
    el(id).disabled = locked;
  }
  el('delete-interview').disabled = el('load').disabled = locked || !el('history').value;
  el('send').disabled = busy || (voice?.active && voice.stage !== 'review') || session?.status !== 'active';
  el('answer').disabled = el('send').disabled || !!session?.pending_turn;
  el('send').textContent = session?.pending_turn ? 'Retry saved answer' : 'Send answer';
  el('export').disabled = busy || !session;
  voice?.controls(busy);
  if (studio) syncStudio();
}

function bubble(role, text) {
  const box = document.createElement('article');
  box.className = role;
  const title = document.createElement('strong');
  title.textContent = role === 'user' ? 'YOU' : 'INTERVIEWER';
  const content = document.createElement('div');
  content.textContent = text;
  box.append(title, content);
  el('messages').append(box);
  el('messages').scrollTop = el('messages').scrollHeight;
  return content;
}

function render() {
  el('messages').replaceChildren();
  for (const m of session.messages) {
    const content = bubble(m.role, m.content);
    if (m.category) {
      const note = document.createElement('small');
      const method = m.probe ? 'Follow-up · ' + m.probe : m.kind === 'hypothetical' ? 'Hypothetical scenario' :
        m.fallback_reason === 'cooldown' ? 'Guided fallback · model temporarily paused' :
        m.generation_method === 'guided_recovery' ? 'Guided fallback' : m.sources?.length ? 'Source excerpts available' : 'Standard question';
      note.textContent = m.category.toUpperCase() + ' · ' + method;
      content.parentElement.append(note);
    }
    if (m.sources?.length) {
      const details = document.createElement('details');
      const summary = document.createElement('summary');
      summary.textContent = 'View source excerpts';
      details.append(summary);
      for (const source of m.sources) {
        const p = document.createElement('p');
        const meaning = source.id.startsWith('JD-') ? 'Job description' :
          source.id.startsWith('RESUME-') ? 'Résumé claim' : 'Candidate answer';
        p.textContent = meaning + ' · ' + source.id + ' — ' + source.text;
        details.append(p);
      }
      content.parentElement.append(details);
    }
  }
  el('title').textContent = session.role;
  el('status').textContent = session.status === 'completed' ? 'Interview complete. Your review record is ready.' : '';
  if (session.pending_turn) {
    el('answer').value = session.pending_turn.answer;
    el('text-fallback').open = true;
    el('status').textContent = 'Answer saved. Retry to prepare the next question.';
  }
  controls();
  el('messages').scrollTop = el('messages').scrollHeight;
}

function requestDeadline(ms) {
  return typeof AbortSignal !== 'undefined' && AbortSignal.timeout ? AbortSignal.timeout(ms) : undefined;
}

async function api(url, options) {
  const response = await fetch(url, {signal:requestDeadline(30000), ...options});
  const data = await response.json();
  if (!response.ok) throw Error(data.error || 'Request failed');
  return data;
}

function openSession(data, typed) {
  session = data;
  openedAt = Date.now();
  el('conflict').hidden = true;
  el('draft').textContent = '';
  el('answer').value = '';
  el('text-fallback').open = typed;
  el('voice-timing').textContent = '';
  if (voice.ready) el('voice-status').textContent = '';
  if (studio) {
    window.history.replaceState(null, '', '?session=' + encodeURIComponent(session.id));
    el('model').value = session.model;
    el('timer').textContent = '00:00';
    window.scrollTo(0,0);
  }
  render();
}

async function loadSession(id) {
  busy = true;
  controls();
  try {
    const data = await api('/api/sessions/' + encodeURIComponent(id));
    if (el('saved').open) el('saved').close();
    openSession(data, true);
  } catch (error) {
    el(el('saved').open ? 'history-status' : 'setup-error').textContent = error.message;
  } finally {
    busy = false;
    controls();
  }
}

async function showHistory() {
  const select = el('history');
  select.replaceChildren();
  el('history-status').textContent = 'Loading…';
  el('saved').showModal();
  busy = true;
  controls();
  try {
    const rows = await api('/api/sessions');
    for (const row of rows) {
      const option = new Option(row.role + ' · ' + row.status + ' · ' + new Date(row.created).toLocaleString(), row.id);
      option.dataset.version = row.version;
      select.add(option);
    }
    el('history-status').textContent = rows.length ? '' : 'No saved interviews yet.';
  } catch (error) {
    el('history-status').textContent = error.message;
  } finally {
    busy = false;
    controls();
  }
}

async function deleteInterview() {
  const select = el('history'), option = select.selectedOptions[0];
  if (busy || voice.active || !option) return;
  const id = option.value;
  if (!window.confirm('Delete “' + option.text + '”?\n\nThis removes the saved résumé, job description and answers from Cadence. Exported copies stay on your device. This cannot be undone.')) return;
  busy = true;
  controls();
  try {
    await api('/api/sessions/' + encodeURIComponent(id), {
      method:'DELETE', headers:{'If-Match':'"' + option.dataset.version + '"'}
    });
    option.remove();
    for (let i = 1; i <= 20; i++) forgetRequest('turnRequest:' + id + ':' + i);
    if (session?.id === id) {
      busy = false;
      resetStudio();
    }
    el('history-status').textContent = select.value ? 'Interview deleted.' : 'No saved interviews left.';
  } catch (error) {
    el('history-status').textContent = error.message;
  } finally {
    busy = false;
    controls();
  }
}

const documentLimit = 10_000;
// Match Python's character count, including characters outside the BMP.
const documentLength = text => Array.from(text).length;

function updateDocument(target) {
  const doc = docs[target];
  const filled = !!el(target).value.trim();
  const tile = el(doc.prefix + '-drop');
  tile.classList.toggle('filled', filled);
  icon(tile.querySelector('[data-icon]'), filled ? 'check' : 'upload');
  el(target + '-name').textContent = filled ? doc.filename || doc.label + ' added' :
    target === 'resume' ? 'Upload résumé' : 'Upload job description';
  el('edit-' + target).textContent = filled ? 'Review text' : 'Paste text';
  el('edit-' + target).setAttribute('aria-label', el('edit-' + target).textContent + ' · ' + doc.label);
  if (studio && !session) updateIntro();
}

function updateIntro() {
  const prepared = el('role').value.trim() && el('resume').value.trim() && el('description').value.trim();
  el('intro').textContent = !prepared ? 'Add a role, résumé and job description to begin.' :
    el('written').checked ? 'Type your answers at your own pace.' :
    'Start the interview and wait for Listening before you answer.';
}

function editDocument(target, imported) {
  const doc = docs[target], field = el(target), editor = el('editor');
  const previous = field.value;
  for (const id of Object.keys(docs)) el(id).hidden = id !== target;
  field.readOnly = !!session;
  field.value = session ? session[doc.kind] || '' : imported?.text ?? previous;
  el('editor-title').textContent = doc.label;
  el('review-note').textContent = session ? 'Saved with this interview.' :
    imported?.warnings?.join(' ') || 'Check the text before saving. Scanned PDFs need OCR.';
  el('save-doc').hidden = !!session;
  field.oninput = () => {
    const length = documentLength(field.value);
    const over = length > documentLimit;
    el('count').textContent = length.toLocaleString('en-US') + ' / ' + documentLimit.toLocaleString('en-US') + (over ? ' · Shorten the text to save' : ' characters');
    el('save-doc').disabled = over;
  };
  field.oninput();
  editor.onclose = () => {
    if (editor.returnValue !== 'save' || session) field.value = previous;
    else {
      doc.filename = field.value.trim() ? imported?.name || doc.filename : '';
      el(doc.prefix + '-import').textContent = '';
      el('setup-error').textContent = '';
      updateDocument(target);
    }
  };
  editor.returnValue = '';
  el('save-doc').onclick = () => editor.close('save');
  editor.showModal();
  field.focus();
}

async function importDocument(target, file) {
  if (!file || busy || session || micTest) return;
  const doc = docs[target], status = el(doc.prefix + '-import');
  el(doc.prefix + '-file').value = '';
  if (file.size > 10 * 1024 * 1024) {
    status.textContent = 'File exceeds 10 MB. Previous text unchanged.';
    return;
  }
  busy = true;
  controls();
  status.textContent = 'Extracting document text…';
  try {
    const data = await api('/api/documents/extract?kind=' + doc.kind + '&filename=' + encodeURIComponent(file.name), {
      method:'POST', headers:{'Content-Type':'application/octet-stream'}, body:file
    });
    status.textContent = '';
    editDocument(target, {...data, name:file.name});
  } catch (error) {
    status.textContent = error.message + ' Previous text unchanged.';
  } finally {
    busy = false;
    controls();
  }
}

el('setup').onsubmit = async event => {
  event.preventDefault();
  if (busy || session || micTest) return;
  for (const [id, doc] of Object.entries(docs)) {
    if (!el(id).value.trim() || documentLength(el(id).value) > documentLimit) {
      el('setup-error').textContent = 'Add or review the ' + doc.label.toLowerCase() + ' to continue.';
      el('edit-' + id).focus();
      return;
    }
  }
  const spoken = el('spoken').checked;
  el('setup-error').textContent = '';
  busy = true;
  controls();
  try {
    const data = await api('/api/sessions', {method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({role:el('role').value, experience:el('experience').value,
        job_description:el('description').value, resume:el('resume').value,
        question_limit:Number(el('limit').value), model:el('model').value})});
    openSession(data, !spoken || !voice.ready);
  } catch (error) {
    el('setup-error').textContent = error.message;
  } finally {
    busy = false;
    controls();
  }
  if (session && spoken && voice.ready) await voice.start();
};

async function showReview() {
  const body = el('review-body'), id = session.id;
  body.textContent = 'Preparing review…';
  el('debrief').showModal();
  const add = (tag, text, parent = body) => {
    const node = document.createElement(tag);
    node.textContent = text;
    parent.append(node);
    return node;
  };
  try {
    const report = await api('/api/sessions/' + id + '/report');
    if (session?.id !== id || !el('debrief').open) return;
    const review = report.review;
    body.replaceChildren();
    add('h3', report.role + ' · ' + report.answered_questions + ' answers');
    add('p', report.review_note);
    if (review) {
      add('h3', 'Conversation highlights');
      add('p', 'First answer excerpt in each section. Guided follow-ups ' + (review.follow_ups.map(n => 'Q' + n).join(', ') || '0') + '.');
      for (const item of review.sections) {
        const name = item.category === 'hr' ? 'HR' : item.category.charAt(0).toUpperCase() + item.category.slice(1);
        add('strong', name + ' · ' + item.count + (item.count === 1 ? ' answer' : ' answers') + ' · Q' + item.question_number);
        add('blockquote', item.quote);
      }
      if (review.clarifications?.length) {
        add('h3', 'Details to clarify');
        add('p', 'These statements may refer to different work. Check the context with the candidate.');
        for (const flag of review.clarifications) {
          add('strong', (flag.term || 'Personal responsibilities') + ' · ' +
            (flag.source === 'RESUME' ? 'Résumé claim' : flag.source));
          add('blockquote', flag.quote);
          add('strong', 'Candidate answer · Q' + flag.answer_number);
          add('blockquote', flag.answer_quote);
          if (flag.response) {
            add('strong', 'Clarification · Q' + flag.asked);
            add('blockquote', flag.response);
          } else {
            add('p', 'Open for human follow-up');
          }
        }
      }
      if (review.topics.length) {
        add('h3', 'Job description topics');
        const asked = review.topics.filter(item => item.asked.length).length;
        add('p', asked + ' of ' + review.topics.length + ' extracted topics appeared in questions. A mention alone does not demonstrate proficiency.');
        const table = add('table', '');
        const heading = add('tr', '', table);
        for (const title of ['Topic', 'In questions', 'In answers']) add('th', title, heading);
        for (const item of review.topics) {
          const row = add('tr', '', table);
          add('th', item.term, row);
          add('td', item.asked.map(n => 'Q'+n).join(', ') || '—', row);
          add('td', item.mentioned.map(n => 'Q'+n + (item.denied?.includes(n) ? ' (no experience reported)' : '')).join(', ') || '—', row);
        }
      }
      if (review.practice) {
        add('h3', 'Practice prompt for Q' + review.practice.question_number);
        add('p', review.practice.prompt);
      }
    }
    add('h3', 'Full answers');
    report.evidence.forEach((row,i) => {
      const details = add('details', '');
      add('summary', 'Q' + (i+1) + ' · ' + row.question, details);
      add('blockquote', row.answer, details);
    });
  } catch (error) {
    body.textContent = 'Could not load this review. ' + error.message;
  }
}

// Storage can be disabled by the browser. Saved server-side turns still
// provide the request ID after reload, and drafts can retry in the same tab.
const requestIds = new Map();
function requestFor(key) {
  if (session.pending_turn) return session.pending_turn.request_id;
  let id = requestIds.get(key);
  try { id ||= localStorage.getItem(key); } catch {}
  id ||= crypto.randomUUID();
  requestIds.set(key, id);
  try { localStorage.setItem(key, id); } catch {}
  return id;
}
function forgetRequest(key) {
  requestIds.delete(key);
  try { localStorage.removeItem(key); } catch {}
}

async function submitAnswer(answer,voiceMode){
 answer=answer.trim();if(!answer||busy)return false;
 if(answer.length>3000){el('status').textContent='Please shorten your answer to 3,000 characters.';return false;}
 const previousMessageCount=session.messages.length;
 const key=`turnRequest:${session.id}:${session.question_count}`;
 const requestId=requestFor(key);
 const payload={answer,request_id:requestId,turn_id:session.question_count,version:session.version||0,voice_mode:voiceMode};
 busy=true;controls();bubble('user',answer);const response=bubble('assistant','');
 el('status').textContent='Checking sources and preparing the next question...';let completed=false;
 try{
  const r=await fetch(`/api/sessions/${session.id}/answer`,{method:'POST',signal:requestDeadline(45000),headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  if(!r.ok)throw Error((await r.json()).error);
  const reader=r.body.getReader(),decoder=new TextDecoder();let buffer='';
  function consume(line){if(!line.trim())return;const item=JSON.parse(line);if(item.type==='accepted'){session=item.session;el('status').textContent='Answer saved. Preparing the next question...';}else if(item.type==='delta')response.textContent+=item.text;else if(item.type==='done'){session=item.session;completed=true;}else if(item.type==='error')throw Error(item.error);}
  while(true){const {value,done}=await reader.read();buffer+=decoder.decode(value,{stream:!done});let index;while((index=buffer.indexOf('\n'))>=0){consume(buffer.slice(0,index));buffer=buffer.slice(index+1);}if(done){consume(buffer);break;}}
  if(!completed)throw Error('The response ended early. Please retry.');
  forgetRequest(key);el('answer').value='';render();
  return true;
 }catch(error){
  try{
   session=await api(`/api/sessions/${session.id}`);render();
   const advanced = session.messages.length > previousMessageCount;
   const otherPending = session.pending_turn && session.pending_turn.answer !== answer;
   if(advanced || otherPending){
    forgetRequest(key);
    if(!session.pending_turn) el('answer').value='';
    if(advanced && session.messages[previousMessageCount]?.role==='user' && session.messages[previousMessageCount]?.content===answer) {
      if(session.pending_turn && voice.active) voice.stop('Voice paused. Another answer is already saved.');
      return true;
    }
    el('draft').textContent=answer;
    el('conflict').hidden=false;
    if(voice.active) voice.stop('Voice paused. Another tab updated this interview.');
    el('status').textContent='Another tab answered that question. Your unsent draft is kept separately below.';
    return false;
   }
  }catch{render();}
  el('status').textContent=`${error.message} Your answer transcript is retained.`;return false;
 }finally{busy=false;controls();}
}
el('reply').onsubmit=async event=>{
 event.preventDefault();
 const answer=session?.pending_turn?.answer||el('answer').value.trim();
 if(!answer||busy)return;
 if(voice.active){
   if(voice.stage==='review')await voice.respond(answer,voice.epoch);
   return;
 }
 // The API calls the question strategy voice_mode for both input methods.
 // Retrying a saved answer here must never request microphone access.
 await submitAnswer(answer, session?.pending_turn?.voice_mode || el('voice-mode').value);
};
voice=new InterviewVoice({getSession:()=>session,submitAnswer,onChange:controls,onTranscript:text=>{el('answer').value=text;}});
voice.check();

el('export').onclick=async()=>{try{const data=await api(`/api/sessions/${session.id}/report`);const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=`interview-${session.id}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(error){el('status').textContent=error.message;}};

function syncStudio() {
  const active = session?.status === 'active', done = session?.status === 'completed';
  const phase = micTest ? 'testing' : voice.active ? voice.stage : done ? 'completed' :
    session ? busy ? 'thinking' : session.pending_turn ? 'review' : 'ready' : 'idle';
  const labels = {idle:'Standby', testing:'Mic test', ready:'Your turn', completed:'Complete', permission:'Microphone access',
    preparing:'Preparing voice', speaking:'Interviewer speaking', listening:'Listening',
    transcribing:'Transcribing', thinking:'Preparing question', review:'Review answer'};
  const previous = el('stage').dataset.phase;
  el('stage').dataset.phase = phase;
  el('indicator').textContent = labels[phase];
  document.body.classList.toggle('in-session', !!session);
  el('setup').hidden = !!session;
  el('overview').hidden = !session;
  el('new').hidden = !session;
  el('another').hidden = !done;
  el('review-interview').hidden = !done;
  el('review-interview').disabled = busy || voice.active;
  el('transcript').hidden = !session;
  el('position').hidden = !session;
  el('check-mic').hidden = !!session;
  el('check-mic').disabled = busy || !voice.ready;
  icon(el('check-mic'), micTest ? 'stop' : 'mic', micTest ? 'Stop test' : 'Test microphone');
  el('mic-state').hidden = !session;
  el('model').disabled = !!session || busy;
  el('load').disabled ||= !el('history').value;
  el('text-fallback').hidden = !active || (voice.active && phase !== 'review');
  if (phase === 'permission') el('text-fallback').open = false;
  el('voice-actions').hidden = !active || (voice.active && phase !== 'review');
  el('mic-box').hidden = phase !== 'listening' && !micTest;
  icon(el('mic-state'), 'mic', phase === 'listening' ? 'Mic on' : 'Mic off');
  icon(el('setup-heading'), 'sliders', session ? 'Interview overview' : 'Interview setup');
  icon(el('start'), 'play', busy && !session && !el('saved').open ? 'Please wait…' : 'Start interview');
  const unavailable = !voice.ready && voice.checked;
  el('availability').classList.toggle('online', voice.ready);
  el('availability').textContent = voice.ready ? 'Voice ready' : unavailable ? 'Voice unavailable' : 'Checking voice…';
  el('spoken').disabled = !voice.ready;
  if (!voice.checked && el('spoken').checked) el('start').disabled = true;
  if (unavailable) el('written').checked = true;
  el('voice-status').hidden = !el('voice-status').textContent || (done && !voice.active);
  el('intro').hidden = !!session || !el('voice-status').hidden;
  if (!session) updateIntro();
  const last = session?.messages.filter(m => m.role === 'assistant').at(-1);
  el('question').textContent = last?.content || (micTest ? 'Check your microphone' : 'Ready when you are');
  if (!session) return;
  el('seniority').textContent = session.experience || '';
  el('progress-label').textContent = 'Question ' + session.question_count + ' of ' + session.question_limit;
  el('position').textContent = el('progress-label').textContent;
  el('category').textContent = done ? 'Complete' : last?.category || '';
  el('progress').max = session.question_limit;
  el('progress').value = session.question_count;
  el('session-settings').textContent = el('voice-mode').selectedOptions[0].text + ' · ' +
    (el('voice-pause').value === 'relaxed' ? 'Extra thinking time' : 'Automatic turn-taking');
  for (const [id, doc] of Object.entries(docs)) el('view-' + id).disabled = !session[doc.kind];
  if (previous !== phase && phase === 'review') el('reply').scrollIntoView({block:'nearest'});
}

function resetStudio() {
  if (busy || voice.active) return;
  session = null;
  window.history.replaceState(null, '', location.pathname);
  el('setup').reset();
  if (!el('model').value) el('model').selectedIndex = 0;
  for (const [id, doc] of Object.entries(docs)) {
    doc.filename = '';
    el(id).value = '';
    el(doc.prefix + '-import').textContent = '';
    updateDocument(id);
  }
  el('messages').replaceChildren();
  el('review-body').replaceChildren();
  el('draft').textContent = '';
  el('conflict').hidden = true;
  for (const id of ['status','voice-timing','setup-error']) el(id).textContent = '';
  if (voice.ready) el('voice-status').textContent = '';
  el('answer').value = '';
  el('timer').textContent = '00:00';
  controls();
  el('role').focus();
}

function initStudio() {
  studio = true;
  document.querySelectorAll('[data-icon]').forEach(node => icon(node, node.dataset.icon));
  document.querySelectorAll('[data-close]').forEach(node => node.onclick = () => node.closest('dialog').close());
  initDisplay();
  el('check-mic').onclick = () => micTest ? stopMicTest('Microphone test stopped.') : testMicrophone();
  window.addEventListener('pagehide', () => stopMicTest('Microphone test stopped.'));
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) stopMicTest('Microphone test stopped when you left the tab.');
  });
  el('help').onclick = () => el('guide').showModal();
  for (const id of ['preferences','change-settings','audio-config']) el(id).onclick = () => el('settings').showModal();
  el('voice-mode').onchange = el('voice-pause').onchange = controls;
  el('written').onchange = el('spoken').onchange = controls;
  el('role').oninput = updateIntro;
  el('less').onclick = () => el('limit').stepDown();
  el('more').onclick = () => el('limit').stepUp();
  el('new').onclick = el('another').onclick = resetStudio;
  el('sessions').onclick = showHistory;
  el('delete-interview').onclick = deleteInterview;
  el('history').onchange = controls;
  el('review-interview').onclick = showReview;
  el('load').onclick = () => loadSession(el('history').value);
  for (const [id, doc] of Object.entries(docs)) {
    const file = el(doc.prefix + '-file'), tile = el(doc.prefix + '-drop');
    file.onchange = () => importDocument(id, file.files[0]);
    tile.ondragover = event => { event.preventDefault(); tile.classList.add('drag'); };
    tile.ondragleave = () => tile.classList.remove('drag');
    tile.ondrop = event => {
      event.preventDefault();
      tile.classList.remove('drag');
      importDocument(id, event.dataTransfer.files[0]);
    };
    el('view-' + id).onclick = el('edit-' + id).onclick = () => editDocument(id);
    updateDocument(id);
  }
  controls();
  el('timer').title = 'Time since opening this interview';
  setInterval(() => {
    if (session?.status !== 'active') return;
    const elapsed = Math.floor((Date.now() - openedAt) / 1000);
    el('timer').textContent = [Math.floor(elapsed / 60), elapsed % 60].map(n => String(n).padStart(2,'0')).join(':');
  }, 1000);
  drawScene();
}

const paths = {
  moon:'M20.8 14A9 9 0 0 1 10 3.2 9 9 0 1 0 20.8 14z',
  sun:'M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5',
  expand:'M4 9V4h5m6 0h5v5M4 15v5h5m6 0h5v-5',
  shrink:'M9 4v5H4m16 0h-5V4M4 15h5v5m6 0v-5h5',
  stop:'M5 5h14v14H5z',
  history:'M3 5v5h5 M3 10a9 9 0 1 1 1 7 M12 7v5l3 2',
  settings:'M10 2h4l.6 2.6 2 .9 2.4-1.1 2.6 3.9-2 1.9v3.6l2 1.9-2.6 3.9-2.4-1.1-2 .9L14 22h-4l-.6-2.6-2-.9L5 19.6l-2.6-3.9 2-1.9v-3.6l-2-1.9L5 4.4l2.4 1.1 2-.9z M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0',
  help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M9 9a3 3 0 1 1 4.5 2.6Q12 12.5 12 14 M12 17h.01',
  sliders:'M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  plus:'M12 5v14M5 12h14', minus:'M5 12h14', close:'M5 5l14 14M19 5 5 19',
  upload:'M12 15V3m-5 5 5-5 5 5 M3 15v4q0 2 2 2h14q2 0 2-2v-4',
  mic:'M9 5a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0z M5 10v1a7 7 0 0 0 14 0v-1M12 18v4M9 22h6',
  keyboard:'M2 5h20v14H2z M6 9h.1M10 9h.1M14 9h.1M18 9h.1M6 12h.1M10 12h.1M14 12h.1M18 12h.1M8 15h8',
  play:'M6 4v16l14-8z', file:'M5 3h9l5 5v13H5zM14 3v6h5M8 13h8m-8 4h5',
  clock:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2',
  check:'M4 12l5 5L20 6',
  chat:'M4 3h16q2 0 2 2v11q0 2-2 2H9l-6 4V5q0-2 1-2z M8 9h9m-9 4h6',
  download:'M12 3v12m-5-5 5 5 5-5 M3 16v3q0 2 2 2h14q2 0 2-2v-3',
  text:'M4 5h16M4 10h12M4 15h16M4 20h8',
  shield:'M12 2l8 3v6q0 7-8 11-8-4-8-11V5z M8 12l3 3 5-6'
};

function icon(node, key, label = node.textContent) {
  if (node.firstElementChild?.dataset.symbol === key && node.textContent === label) return;
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.dataset.symbol = key;
  svg.setAttribute('viewBox','0 0 24 24');
  svg.setAttribute('aria-hidden','true');
  const path = document.createElementNS(svg.namespaceURI,'path');
  path.setAttribute('d', paths[key]);
  svg.append(path);
  if (node.firstElementChild?.dataset.symbol) node.firstElementChild.remove();
  if (node.textContent !== label) node.textContent = label;
  node.prepend(svg);
}

function initDisplay() {
  function setTheme(dark) {
    document.documentElement.classList.toggle('dark', dark);
    document.querySelector('meta[name="theme-color"]').content = dark ? '#0c101e' : '#f5f6fa';
    el('theme').setAttribute('aria-pressed', String(dark));
    el('theme').title = dark ? 'Use light theme' : 'Use dark theme';
    icon(el('theme'), dark ? 'sun' : 'moon');
  }
  let savedTheme;
  try { savedTheme = localStorage.getItem('cadenceTheme'); } catch {}
  setTheme(savedTheme === 'dark');
  el('theme').onclick = () => {
    const dark = !document.documentElement.classList.contains('dark');
    setTheme(dark);
    try { localStorage.setItem('cadenceTheme', dark ? 'dark' : 'light'); } catch {}
  };

  function focusView(on) {
    document.body.classList.toggle('immersive', on);
    const button = el('expand');
    button.title = on ? 'Exit full screen' : 'Full screen';
    button.setAttribute('aria-label', button.title);
    icon(button, on ? 'shrink' : 'expand');
    window.scrollTo(0,0);
  }
  // Keep dialogs, answer correction and transcript accessible in full screen.
  document.addEventListener('fullscreenchange', () => focusView(!!document.fullscreenElement));
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !document.fullscreenElement && !document.querySelector('dialog[open]') &&
        document.body.classList.contains('immersive')) focusView(false);
  });
  el('back-to-setup').onclick = el('expand').onclick = async () => {
    if (document.fullscreenElement) {
      await document.exitFullscreen();
    } else if (document.body.classList.contains('immersive')) {
      focusView(false);
    } else {
      try { await document.documentElement.requestFullscreen(); }
      catch { focusView(true); } // Also works in browsers without the full-screen API.
    }
  };
}

function stopMicTest(message) {
  if (!micTest) return;
  const test = micTest;
  micTest = null;
  clearInterval(test.timer);
  clearTimeout(test.timeout);
  test.stream?.getTracks().forEach(track => { track.onended = null; track.stop(); });
  test.context?.close().catch(() => {});
  el('mic-level').value = 0;
  el('voice-status').textContent = message;
  controls();
}

async function testMicrophone() {
  if (micTest || session || busy || !voice.ready) return;
  const test = micTest = {};
  el('voice-status').textContent = 'Allow microphone access. This check stays on your device.';
  controls();
  try {
    test.context = new AudioContext();
    const stream = await navigator.mediaDevices.getUserMedia({audio:true});
    if (test !== micTest) {
      stream.getTracks().forEach(t => t.stop());
      return;
    }
    test.stream = stream;
    stream.getTracks().forEach(t => t.onended = () => stopMicTest('Microphone disconnected. Try another input.'));
    await test.context.resume();
    if (test !== micTest) return;
    const analyser = test.context.createAnalyser();
    const samples = new Float32Array(analyser.fftSize);
    test.context.createMediaStreamSource(stream).connect(analyser);
    el('voice-status').textContent = 'Say a few words. The test ends in 8 seconds.';
    let hits = 0;
    test.timer = setInterval(() => {
      analyser.getFloatTimeDomainData(samples);
      const rms = Math.sqrt(samples.reduce((sum,v) => sum + v*v, 0) / samples.length);
      el('mic-level').value = Math.min(1, Math.sqrt(rms*5));
      if (rms > .002 && ++hits === 4) el('voice-status').textContent = 'Sound detected. Watch the level as you speak.';
    }, 60);
    test.timeout = setTimeout(() => stopMicTest(hits >= 4 ?
      'Sound detected. Your microphone is now off.' : 'No clear signal. Check your input device and try again.'), 8000);
  } catch {
    if (test === micTest) stopMicTest('Microphone unavailable. Check your permissions or choose Text.');
  }
}

function drawScene() {
  const canvas = el('avatar'), c = canvas.getContext('2d');
  if (!c || typeof Path2D === 'undefined' || !c.roundRect) return;
  const {PI, sin, exp} = Math, TAU = 2 * PI;
  function grad(g,stops){stops.forEach((v,i)=>g.addColorStop(i/(stops.length-1),v));return g}
  const linear=(y,h,...cols)=>grad(c.createLinearGradient(0,y,0,y+h),cols);
  const radial=(x,y,r,...cols)=>grad(c.createRadialGradient(x,y,0,x,y,r),cols);
  function paint(p,f,s,w=1){if(f){c.fillStyle=f;c.fill(p)}if(s){c.strokeStyle=s;c.lineWidth=w;c.stroke(p)}}
  function oval(x,y,a,b,f,s,w){let p=new Path2D;p.ellipse(x,y,a,b,0,0,TAU);paint(p,f,s,w)}
  function path(d,...args){paint(new Path2D(d),...args)}
  function box(x,y,w,h,r,...args){let p=new Path2D();p.roundRect(x,y,w,h,r);paint(p,...args)}
  function mark(x,y,s,col){c.save();c.translate(x,y);c.scale(s,s);[10,23,34,20,10].forEach((h,i)=>box(i*7-16,-h/2,4,h,2,col));c.restore()}
  function glow(col,n){c.shadowColor=col;c.shadowBlur=n}
  function flat(){c.shadowBlur=0;c.shadowColor='transparent'}

  // The avatar mirrors the interview state. No camera or emotion inference.
  function paintAvatar(phase, t, dt, volume, level, still) {
    const listen = phase === 'listening' || phase === 'testing';
    const think = ['preparing','thinking','transcribing'].includes(phase);
    const complete = phase === 'completed';
    const happy = phase === 'idle' || complete;
    const followUp = phase === 'speaking' && session?.messages.at(-1)?.probe;
    const col = listen ? '#69f3db' : think ? '#dfacff' :
      happy || followUp ? '#ffce95' : '#8ee5ff';
    const vol = still ? 0 : volume;
    const focus = think ? Math.min(1, dt * 4) : 0;
    const nod = listen && !still ? level * sin(dt * 6) * .85 : 0;
    const lean = (listen ? 4 : think ? -5 : followUp ? 3 : sin(t * 1.7) * 1.4) * Math.min(1, dt * 4);
    c.clearRect(0, 0, canvas.width, canvas.height);
    c.save();
    c.scale(1.15, 1.15);
    c.translate(261, 178 + 4 * sin(t * 1.9));
    // Porcelain collar and shoulders
    glow('#050921a8',26);oval(0,212,130,58,linear(154,112,'#b5bcff','#5963af','#232847'));flat();
    path('M-136 223 Q-131 162 -46 152 L46 152 Q131 162 136 223 C103 285 -103 285 -136 223Z',radial(-21,166,152,'#fff','#bac9f5','#6477c1','#2a3568'),'#b9c6ff',1.6);
    oval(0,166,79,30,'#20294e','#7e93cc',5);
    oval(0,159,64,27,'#10172d',col,2);
    box(-40,209,80,39,19,'#222a50','#d0deff',2);mark(0,228,.83,col);
    c.translate(1+sin(t*1.7)*3,vol*2+nod*11);c.rotate(lean*PI/180);
    // Headphones
    for(let side of [-1,1]){
     c.save();c.scale(side,1);c.translate(189,1);
     oval(1,4,36,69,linear(-65,134,'#dbedff','#667cce','#363774','#8387d7'));
     oval(7,4,25,57,'#192349','#788fe4',2);
     glow(col,14);oval(14,4,12,41,null,col,3);flat();
     box(10,-17,7,42,4,col); c.restore()
    }
    const shell='M-201 7 C-201 -107 -147 -151 0 -151 C147 -151 201 -107 201 7 C201 118 142 158 0 158 C-142 158 -201 118 -201 7Z';
    glow('#050919ac',35);path(shell,radial(-59,-130,337,'#ffffff','#e4ecff','#aebced','#6577bb','#303761'),'#c5d7ff',2);flat();
    path('M-186 -50 C-164 -125 -100 -145 14 -143 C98 -143 152 -119 177 -77 C136 -127 25 -135 -51 -124 Q-142 -114 -186 -50Z','#ffffff9c');
    path('M-158 103 Q-95 147 2 141 Q110 141 162 96 Q125 152 0 154 Q-111 154 -158 103Z','#dedfff70');
    c.translate((think?-13:listen?7:sin(t*1.3)*3),4+nod*4-focus*5);
    const visor='M-173 1 C-173 -83 -126 -110 0 -110 C126 -110 173 -83 173 1 C173 84 128 118 0 118 C-128 118 -173 84 -173 1Z';
    path(visor,'#10172f',linear(-120,250,'#566598','#93acfa','#f4fbff'),12);
    path(visor,radial(-25,-130,270,'#394671','#101934','#050c20','#182950'),'#101733',6);
    path('M-160 -17 C-144 -115 54 -119 124 -73 C25 -87 -57 -52 -130 -13 Q-160 5 -160 -17Z','#cce5ff0e');
    path('M-144 -49 Q-113 -91 -31 -93',null,'#dbeeff55',3);
    // Eyes, brows, warm cheeks
    let blink=1;
    blink -= .97 * exp(-(((t % 3.85 - 2.9) / .076) ** 2));
    for(let side of [-1,1]){
      c.save();c.translate(side*74,1);let gazeX=-13*focus+sin(t*.95)*2,gazeY=-10*focus+nod*2;
      oval(14*side,41,38,17,radial(14*side,41,38,'#fa92b445','#f985ae00'));
      let by=-49-(listen?7:0)-(think?side*10:vol*4)-2*sin(t*2);
      c.beginPath();c.moveTo(-23,by+3);c.quadraticCurveTo(0,by-10,22,by+3);c.lineWidth=5;c.strokeStyle='#96bcf5';c.stroke();
      c.translate(gazeX,gazeY);c.scale(1,blink);
      glow('#4aaaff',17);
      if(complete){
       path('M-23 7 Q0 -26 23 7',null,'#aafaff',10);
      }else{
       oval(0,0,21,listen?31:28,linear(-30,60,'#ffffff','#a2f3ff','#59b7ff'));
       flat();oval(2,3,11,18,'#192b50');oval(-2,-6,5.5,7,'white');oval(6,9,2.4,3,'#74f4ff');
      }c.restore()
    }
    glow('#79dfff',9);
    if(think){
     for(let j=-1;j<2;j++)oval(j*21,56-6*sin(dt*7-j),5.8,5.8,col);
    }else{
     let w=happy?37:listen?24:31-10*vol,upper=happy?40:47,smile=happy?29:listen?12:17;
     c.beginPath();c.moveTo(-w,upper);c.quadraticCurveTo(0,upper+smile-26*vol,w,upper);
     c.quadraticCurveTo(0,upper+smile+44*vol,-w,upper);
     c.fillStyle='#8aeaff';c.fill();c.strokeStyle='#b9f8ff';c.lineWidth=6;c.stroke();
     if(vol>.23){flat();oval(0,upper+smile*.5+6*vol,w*.59,11*vol,'#0f2854')}
    }
    flat();c.restore();
  }

  // A stable seed prevents flicker on resize.
  function paintWaves() {
    const waves = el('waves'), w = waves.clientWidth, h = waves.clientHeight;
    if (!w || !h) return;
    waves.width=w*2;
    waves.height=h*2;
    const ctx=waves.getContext('2d');
    ctx.scale(2,2);
    let seed=2903;
    function noise() { seed=seed*16807%2147483647; return seed/2147483647; }
    for (let i=0;i<Math.min(560,w*h/480);i++) {
      ctx.fillStyle=i%3?'#8daaff':'#d4c5ff';
      ctx.globalAlpha=.13+noise()*.53;
      const size=.4+noise()*1.1;
      ctx.fillRect(noise()*w,noise()*h,size,size);
    }
    const gradient=ctx.createLinearGradient(0,0,w,0);
    ['#327cff30','#44c5ff','#646aff55','#a86cff','#f4abff38'].forEach((color,i)=>gradient.addColorStop(i/4,color));
    ctx.strokeStyle=gradient;
    const height=Math.min(h,320);
    for (let i=0;i<55;i++) {
      const t=i/54;
      ctx.globalAlpha=.08+.38*Math.pow(t,12);
      ctx.lineWidth=.85;
      ctx.beginPath();
      for(let x=0;x<=w;x+=2) {
        const a=x/w;
        const y=.17*Math.sin(15*a+2.7*t)*Math.sin(7*a-.8) + .08*Math.cos(23*a-2*t) + (t-.5)*.17;
        ctx.lineTo(x,h/2+y*height);
      }
      ctx.stroke();
    }
  }
  new ResizeObserver(paintWaves).observe(el('waves'));
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const stage = el('stage'), waves = el('waves');
  let request, previousPhase, started, lastDraw = -Infinity, mouth = 0;
  function animate(now) {
    if (document.hidden) return;
    const phase = stage.dataset.phase;
    const changed = phase !== previousPhase;
    if (changed) {
      previousPhase = phase;
      started = now;
      mouth = 0;
    }
    const still = motion.matches;
    const speaking = phase === 'speaking';
    const listening = phase === 'listening' || phase === 'testing';
    if (changed || still || now - lastDraw >= (speaking ? 32 : listening ? 55 : 85)) {
      lastDraw = now;
      mouth = speaking && !still ? .35 * mouth + .65 * voice.speechLevel() : 0;
      const level = listening && !still ? el('mic-level').value : mouth;
      waves.style.setProperty('--level', level);
      paintAvatar(phase, still ? 0 : now/1000, still ? 1 : (now-started)/1000, mouth, level, still);
    }
    if (!still) request = requestAnimationFrame(animate);
  }
  function update() {
    cancelAnimationFrame(request);
    animate(performance.now());
  }
  new MutationObserver(update).observe(stage, {attributes:true, attributeFilter:['data-phase']});
  motion.addEventListener('change', update);
  document.addEventListener('visibilitychange', update);
  update();
}

document.addEventListener('DOMContentLoaded', initStudio);
const initialSession = new URLSearchParams(location.search).get('session');
if (initialSession) loadSession(initialSession);
