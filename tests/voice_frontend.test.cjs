// Lifecycle tests with simulated browser devices, not a real microphone test.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');

function harness() {
  const elements = new Map();
  const element = id => { if (!elements.has(id)) elements.set(id, {value: id === 'voice-pause' ? '5000' : 0}); return elements.get(id); };
  const state = {now: 0, submitted: [], transcript: '', session: {status: 'active', messages: [{content: 'Describe your project?'}]}};
  const track = {enabled: true, stop() {this.stopped = true;}};
  const stream = {getTracks: () => [track], getAudioTracks: () => [track]};
  class Audio { pause() {this.paused=true;} removeAttribute() {} async play() {} }
  class Recorder {
    static isTypeSupported() {return true;}
    constructor() {this.state='inactive'; this.mimeType='audio/webm';}
    start() {this.state='recording';}
    stop() {this.state='inactive'; this.ondataavailable?.({data: new Blob(['recording'])}); this.onstop?.();}
  }
  class AudioContext {
    state='running'; async resume() {} async close() {this.state='closed';}
    createMediaStreamSource() {return {connect(){}, disconnect(){}};}
    createAnalyser() {return {fftSize: 2048, getFloatTimeDomainData: data => data.fill(state.level || 0)};}
  }
  const context = vm.createContext({Audio, AudioContext, MediaRecorder: Recorder, Blob, AbortController, Float32Array,
    navigator: {mediaDevices:{getUserMedia:async()=>stream}},
    window:{addEventListener(){}}, document:{getElementById:element,addEventListener(){}},
    URL:{createObjectURL:()=> 'blob:demo', revokeObjectURL(){}}, performance:{now:()=>state.now},
    setInterval:fn=>{state.tick=fn;return 1;},clearInterval:()=>{state.tick=null;},
    fetch:async path=>({ok:true,blob:async()=>new Blob(['wave']),json:async()=>path.endsWith('/status')?{ready:true}:{text:'I built APIs.',retry:false}})
  });
  vm.runInContext(fs.readFileSync('frontend/voice.js','utf8')+'\nglobalThis.InterviewVoice = InterviewVoice;', context);
  const voice = new context.InterviewVoice({getSession:()=>state.session,
    submitAnswer:async text=>{state.submitted.push(text);return true;},onChange(){},onTranscript:text=>state.transcript=text});
  voice.ready=true;
  return {voice,state,context,track,element};
}
const flush = async()=>{for(let n=0;n<15;n++) await Promise.resolve();};

function microphonePreview() {
  const env = harness();
  const {context,state} = env;
  Object.assign(context, {
    location:{search:''}, URLSearchParams,
    setTimeout:(fn,ms)=>{state.timeout=fn;state.duration=ms;return 1;},
    clearTimeout:()=>{state.timeout=null;}
  });
  vm.runInContext(fs.readFileSync('frontend/interviewer.js','utf8'),context);
  return env;
}

test('mic preview shows the signal, sends no audio and releases the input after eight seconds',async()=>{
  const {context,element,state,track}=microphonePreview();
  await flush();
  let calls=0;
  context.fetch=()=>{calls++;throw Error('Unexpected upload');};
  await context.testMicrophone();
  assert.equal(element('start').disabled,true);
  assert.equal(state.duration,8000);
  state.level=.08;
  for(let i=0;i<5;i++)state.tick();
  assert.ok(element('mic-level').value>0);
  assert.match(element('voice-status').textContent,/Sound detected/);
  state.timeout();
  assert.equal(calls,0);
  assert.equal(track.stopped,true);
  assert.equal(state.tick,null);
  assert.equal(element('mic-level').value,0);
  assert.equal(element('start').disabled,false);
});

test('cancelling a microphone preview releases a late permission grant',async()=>{
  const {context,element,track}=microphonePreview();
  await flush();
  let grant;
  context.navigator.mediaDevices.getUserMedia=()=>new Promise(resolve=>{grant=resolve;});
  const pending=context.testMicrophone();
  context.stopMicTest('Cancelled');
  grant({getTracks:()=>[track]});
  await pending;
  assert.equal(track.stopped,true);
  assert.equal(element('voice-status').textContent,'Cancelled');
  assert.equal(element('start').disabled,false);
});

test('denied microphone preview keeps the setup usable',async()=>{
  const {context,element}=microphonePreview();
  await flush();
  context.navigator.mediaDevices.getUserMedia=async()=>{throw Error('Permission denied');};
  await context.testMicrophone();
  assert.match(element('voice-status').textContent,/Microphone unavailable/);
  assert.equal(element('start').disabled,false);
});

test('completed review renders topic references, quotes and full answers as plain text', async()=>{
  const {context,element}=microphonePreview();
  await flush();
  const rendered=[];
  context.document.createElement=tag=>({
    append(){},
    set textContent(text){rendered.push([tag,text]);}
  });
  element('debrief').showModal=()=>{element('debrief').open=true;};
  Object.assign(element('review-body'),{replaceChildren(){},append(){}});
  vm.runInContext("session={id:'review',status:'completed'}",context);
  const answer='We tested <example> in SQL.';
  context.fetch=async url=>({ok:true,json:async()=>({
    role:'Analyst',answered_questions:1,review_note:'For human review.',
    evidence:[{question:'What did you build?',answer}],
    review:{sections:[{category:'technical',question_number:1,quote:answer,count:1}],
      topics:[{term:'SQL',asked:[],mentioned:[1]}],follow_ups:[],
      practice:{question_number:1,prompt:'What was your own role?'}}
  })});
  await context.showReview();
  assert.doesNotMatch(element('review-body').textContent,/Could not load/);
  assert.equal(rendered.filter(([tag,text])=>tag==='blockquote'&&text===answer).length,2);
  assert.ok(rendered.some(([tag,text])=>tag==='td'&&text==='Q1'));
  assert.ok(rendered.some(([tag,text])=>tag==='p'&&text==='What was your own role?'));
});

test('real correction form sends quick mode and resumes playback and listening', async()=>{
  const {context,element,state}=harness();
  Object.assign(context,{
    localStorage:{getItem(){},setItem(){},removeItem(){}},crypto:require('node:crypto').webcrypto,
    location:{search:'?session=mock'},URLSearchParams,TextDecoder,Option:class{}
  });
  const box=()=>({append(){},scrollIntoView(){}});
  context.document.createElement=box;
  Object.assign(element('messages'),box(),{replaceChildren(){}});
  Object.assign(element('history'),{replaceChildren(){},add(){}});
  element('voice-mode').value='quick';
  const session={...state.session,id:'mock',question_count:1,question_limit:4};
  let payload;
  context.fetch=async (path,options)=>{
    if(path.endsWith('/answer')){
      payload=JSON.parse(options.body);
      const updated={...session,question_count:2,messages:[...session.messages,{role:'user',content:payload.answer},{role:'assistant',content:'Next question?'}]};
      return new Response(JSON.stringify({type:'done',session:updated})+'\n');
    }
    return {ok:true,blob:async()=>new Blob(['wav']),json:async()=>path.endsWith('/status')?{ready:true}:path.endsWith('/sessions')?[]:session};
  };
  vm.runInContext(fs.readFileSync('frontend/interviewer.js','utf8'),context);
  await flush();
  const live=vm.runInContext('voice',context);
  await live.start();live.review('Please correct.');
  assert.equal(element('send').disabled,false);
  element('answer').value='I used SQL.';
  await element('reply').onsubmit({preventDefault(){}});
  assert.equal(payload.voice_mode,'quick');assert.equal(live.stage,'speaking');
  live.audio.onended();assert.equal(live.stage,'listening');live.stop();
});

for (const scenario of ['quick','model','retry']) {
  test('typed submission uses the selected strategy without opening the mic: '+scenario, async()=>{
    const {context,element,state}=harness();
    const session={...state.session,id:'demo',question_count:1,question_limit:4};
    if (scenario==='retry') session.pending_turn={request_id:'saved',answer:'Retained answer',voice_mode:'quick'};
    Object.assign(context,{
      localStorage:{getItem(){},setItem(){},removeItem(){}},crypto:require('node:crypto').webcrypto,
      location:{search:'?session=demo'},URLSearchParams,TextDecoder
    });
    context.document.createElement=()=>({append(){}});
    Object.assign(element('messages'),{append(){},replaceChildren(){}});
    element('voice-mode').value=scenario==='quick'?'quick':'model';
    let payload,permissions=0;
    context.navigator.mediaDevices.getUserMedia=async()=>{permissions++;throw Error('unexpected permission request');};
    context.fetch=async (path,options)=>{
      if (path.endsWith('/answer')) {
        payload=JSON.parse(options.body);
        const updated={...session,pending_turn:null,question_count:2,messages:[...session.messages,{role:'user',content:payload.answer},{role:'assistant',content:'Next?'}]};
        return new Response(JSON.stringify({type:'done',session:updated})+'\n');
      }
      return {ok:true,json:async()=>path.endsWith('/status')?{ready:true}:session};
    };
    vm.runInContext(fs.readFileSync('frontend/interviewer.js','utf8'),context);
    await flush();
    if (scenario!=='retry') element('answer').value='Typed answer';
    await element('reply').onsubmit({preventDefault(){}});
    assert.equal(permissions,0);
    assert.equal(payload.voice_mode,scenario==='model'?'model':'quick');
    assert.equal(payload.answer,scenario==='retry'?'Retained answer':'Typed answer');
    assert.equal(element('answer').value,'');
    assert.equal(vm.runInContext('session.question_count',context),2);
  });
}

test('soft short replies and steady noise reach the recognizer without a two-minute wait',async()=>{
  for(const [level,length] of [[.0015,2],[.02,50]]){
    const {voice,state,element}=harness();element('voice-pause').value='2000';
    await voice.start();voice.audio.onended();
    for(let i=0;i<50 && state.tick;i++){state.now+=100;state.level=i<length?level:0;state.tick();}
    await flush();assert.equal(voice.stage,'speaking');voice.stop();
  }
});

test('failed submission and corrected answer keep quick mode and play automatically',async()=>{
  const {voice,element,track}=harness();element('voice-mode').value='quick';
  const requests=[];
  voice.submitAnswer=async (answer,mode)=>{requests.push([answer,mode]);return requests.length===2;};
  await voice.start();voice.audio.onended();voice.finish();await flush();
  assert.equal(voice.stage,'review');assert.equal(track.enabled,false);
  await voice.respond('Corrected answer',voice.epoch);
  assert.deepEqual(requests,[['I built APIs.','quick'],['Corrected answer','quick']]);
  assert.equal(voice.stage,'speaking');voice.audio.onended();assert.equal(track.enabled,true);voice.stop();
});

test('a brief sound reaches recognition instead of hanging or being discarded', async()=>{
  const {voice,state,context}=harness(); await voice.start(); voice.audio.onended();
  context.fetch=async path=>({ok:true,blob:async()=>new Blob(['wave']),json:async()=>({text:'',retry:true,message:'Please repeat.'})});
  state.level=.1; state.now=100;state.tick();state.now=200;state.tick();
  state.level=0;state.now=5300;state.tick();await flush();
  assert.equal(voice.stage,'speaking');assert.equal(state.submitted.length,0);voice.stop();
});
test('resuming speech resets the countdown and manual mode waits for Finish', async()=>{
  for(const pause of ['3000','0']){
    const {voice,state,element}=harness();element('voice-pause').value=pause;
    await voice.start();voice.audio.onended();state.level=.1;
    for(let i=0;i<6;i++){state.now+=100;state.tick();}
    state.level=0;state.now+=2500;state.tick();state.level=.1;state.now+=100;state.tick();
    state.level=0;state.now+=1000;state.tick();assert.equal(voice.stage,'listening');
    state.now+=2000;state.tick();
    if(pause==='0'){assert.equal(voice.stage,'listening');voice.finish();}
    await flush();assert.equal(state.submitted.length,1);voice.stop();
  }
});

test('question plays with microphone disabled, then recording starts', async()=>{
  const {voice,track}=harness(); await voice.start();
  assert.equal(voice.stage,'speaking'); assert.equal(track.enabled,false);
  voice.audio.onended(); assert.equal(voice.stage,'listening'); assert.equal(track.enabled,true);
  voice.stop(); assert.equal(track.stopped,true);
});
test('finish submits recognized speech and speaks the next question', async()=>{
  const {voice,state}=harness(); await voice.start(); voice.audio.onended(); voice.finish(); await flush();
  assert.deepEqual(state.submitted,['I built APIs.']); assert.equal(voice.stage,'speaking'); voice.stop();
});
test('spoken repeat replays the question twice without spending a turn',async()=>{
  const {voice,context,state}=harness();
  const spoken=[];
  context.fetch=async (path,options)=>{
    if(path.endsWith('speak'))spoken.push(JSON.parse(options.body).text);
    return {ok:true,blob:async()=>new Blob(['wav']),json:async()=>({text:'Could you please repeat the question?',retry:false})};
  };
  await voice.start();
  for(let i=0;i<3;i++){voice.audio.onended();voice.finish();await flush();}
  assert.deepEqual(spoken,Array(3).fill(state.session.messages[0].content));
  assert.equal(voice.stage,'review');
  assert.deepEqual(state.submitted,[]);
  voice.stop();
});

test('opt-in transcript review keeps the microphone muted until a corrected answer is sent',async()=>{
  const {voice,element,state,context,track}=harness();
  element('review-speech').checked=true;
  context.fetch=async()=>({ok:true,blob:async()=>new Blob(['audio']),json:async()=>({text:'I saved 14, 2%.',retry:false})});
  await voice.start();voice.audio.onended();voice.finish();await flush();
  assert.equal(voice.stage,'review');
  assert.equal(track.enabled,false);
  assert.equal(state.transcript,'I saved 14, 2%.');
  assert.deepEqual(state.submitted,[]);
  await voice.respond('I saved 14.2%.',voice.epoch);
  assert.deepEqual(state.submitted,['I saved 14.2%.']);
  assert.equal(voice.stage,'speaking');
  voice.stop();
});

test('a normal answer mentioning a repeat request is still submitted',async()=>{
  const {voice,state,context}=harness();
  const text='I asked my teammate to repeat the question.';
  context.fetch=async()=>({ok:true,blob:async()=>new Blob(['audio']),json:async()=>({text,retry:false})});
  await voice.start();voice.audio.onended();voice.finish();await flush();
  assert.deepEqual(state.submitted,[text]);
  voice.stop();
});

test('pause cancels a pending microphone permission response', async()=>{
  const {voice,context,track}=harness(); let grant;
  context.navigator.mediaDevices.getUserMedia=()=>new Promise(resolve=>grant=resolve);
  const starting=voice.start(); voice.stop(); grant({getTracks:()=>[track]}); await starting;
  assert.equal(voice.active,false); assert.equal(track.stopped,true);
});
test('pause prevents stale transcription from submitting an answer', async()=>{
  const {voice,state,context}=harness(); await voice.start(); voice.audio.onended(); let reply;
  context.fetch=()=>new Promise(resolve=>reply=resolve);
  voice.finish(); voice.stop(); reply({ok:true,json:async()=>({text:'stale',retry:false})}); await flush();
  assert.equal(state.submitted.length,0); assert.equal(voice.stage,'idle');
});
test('unclear audio asks for a repeat once without submitting it', async()=>{
  const {voice,state,context}=harness(); await voice.start(); voice.audio.onended();
  context.fetch=async path=>({ok:true,blob:async()=>new Blob(['wave']),json:async()=>({text:'',retry:true,message:'Please repeat.'})});
  voice.finish(); await flush(); assert.equal(voice.stage,'speaking'); assert.equal(state.submitted.length,0);
  voice.audio.onended(); voice.finish(); await flush(); assert.equal(voice.stage,'review');
  assert.equal(voice.active,true);assert.equal(state.submitted.length,0);
  await voice.respond('Corrected response',voice.epoch);
  assert.deepEqual(state.submitted,['Corrected response']);assert.equal(voice.stage,'speaking');
  voice.audio.onended();assert.equal(voice.stage,'listening');voice.stop();
});
test('silence timeout releases the microphone; spoken interruption starts listening', async()=>{
  const {voice,state,track}=harness(); await voice.start(); voice.interrupt();
  assert.equal(voice.stage,'listening'); state.now=21000; state.tick();
  assert.equal(voice.active,false); assert.equal(track.stopped,true);
});
test('end-of-answer pause submits once; completion ends recording', async()=>{
  const {voice,state}=harness(); await voice.start(); voice.audio.onended();
  state.level=0.1; for(let i=0;i<5;i++){state.now+=100;state.tick();}
  state.level=0;state.now+=5100;state.tick();await flush();
  assert.equal(state.submitted.length,1);
  state.session.status='completed'; voice.audio.onended(); assert.equal(voice.active,false);
});
