// Lifecycle tests with simulated browser devices, not a real microphone test.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');

function harness() {
  const elements = new Map();
  const element = id => { if (!elements.has(id)) elements.set(id, {value: id === 'voice-pause' ? 'auto' : 0}); return elements.get(id); };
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
    setTimeout:(fn,ms)=>{state.deadline=fn;state.wait=ms;return 1;},clearTimeout:()=>{state.deadline=null;},
    fetch:async path=>({ok:true,blob:async()=>new Blob(['wave']),json:async()=>path.endsWith('/status')?{ready:true}:{text:'I built APIs.',retry:false}})
  });
  vm.runInContext(fs.readFileSync('frontend/voice.js','utf8')+'\nglobalThis.InterviewVoice = InterviewVoice;', context);
  const voice = new context.InterviewVoice({getSession:()=>state.session,
    submitAnswer:async text=>{state.submitted.push(text);return true;},onChange(){voice.controls(false);},onTranscript:text=>state.transcript=text});
  voice.ready=true;
  return {voice,state,context,track,element};
}
const flush = () => new Promise(resolve => setImmediate(resolve));

test('avatar samples interviewer audio and closes its mouth on silence, pause or listening', async()=>{
  const {voice}=harness();
  await voice.start();
  const samples=new Float32Array(1200);
  samples.fill(.12,600);
  voice.context.decodeAudioData=async()=>({sampleRate:24000,getChannelData:()=>samples});
  await voice.prepareExpression(new Blob(['wave']),voice.audioUrl);
  voice.audio.paused=false;
  voice.audio.currentTime=.012;
  assert.equal(voice.speechLevel(),0);
  voice.audio.currentTime=.031;
  assert.ok(voice.speechLevel()>.4);
  voice.audio.paused=true;
  assert.equal(voice.speechLevel(),0);
  voice.audio.onended();
  assert.equal(voice.levels,null);
  assert.equal(voice.speechLevel(),0);
  voice.stop();
});

test('a late decode after Stop voice cannot revive an old expression',async()=>{
  const {voice}=harness();
  await voice.start();
  let resolve;
  voice.context.decodeAudioData=()=>new Promise(done=>resolve=done);
  const pending=voice.prepareExpression(new Blob(['wave']),voice.audioUrl);
  await flush();
  voice.stop();
  resolve({sampleRate:24000,getChannelData:()=>new Float32Array(600).fill(.1)});
  await pending;
  assert.equal(voice.levels,null);
  assert.equal(voice.speechLevel(),0);
});

test('animation decode failure leaves the current question and microphone sequence intact',async()=>{
  const {voice,track}=harness();
  await voice.start();
  voice.context.decodeAudioData=async()=>{throw Error('Unsupported audio');};
  await voice.prepareExpression(new Blob(['wave']),voice.audioUrl);
  assert.equal(voice.stage,'speaking');
  assert.equal(track.enabled,false);
  voice.audio.onended();
  assert.equal(track.enabled,true);
  voice.stop();
});

async function frames(state, count, level=0) {
  for (let i=0;i<count && state.tick;i++) {
    state.now += 100;
    state.level = typeof level === 'function' ? level(i) : level;
    state.tick();
    await flush();
  }
}
async function answerByVoice(state) {
  await frames(state,5,.08);
  await frames(state,20);
}

function mockTranscripts(context, texts) {
  context.fetch=async path=>({
    ok:true,blob:async()=>new Blob(['wave']),
    json:async()=>({text:texts.shift(),retry:false})
  });
}

test('Next is available but four ordinary voice turns still advance hands-free',async()=>{
  const html=fs.readFileSync('frontend/interviewer.html','utf8');
  assert.doesNotMatch(html,/id="voice-interrupt"|>Pause<|Only when I click/);
  assert.match(html,/id="voice-next"[^>]*>Next</);
  assert.match(html,/id="live-transcript"/);
  assert.match(html,/id="voice-stop"[^>]*>Stop voice/);
  const {voice,state,context,track}=harness();
  mockTranscripts(context,['One.','Two.','Three.','Four.']);
  voice.submitAnswer=async text=>{
    assert.equal(track.enabled,false);
    state.submitted.push(text);
    if (state.submitted.length===4) state.session.status='completed';
    return true;
  };
  await voice.start();
  for(let i=0;i<4;i++){
    assert.equal(voice.stage,'speaking');
    voice.audio.onended();
    await answerByVoice(state);
  }
  voice.audio.onended();
  assert.deepEqual(state.submitted,['One.','Two.','Three.','Four.']);
  assert.equal(track.stopped,true);
});

test('Next is disabled on silence and double clicking after speech submits just once',async()=>{
  const {voice,state,track,element}=harness();
  const next=element('voice-next');
  await voice.start();
  assert.equal(element('live-answer').hidden,true);
  voice.audio.onended();
  assert.equal(element('live-answer').hidden,false);
  await frames(state,8);
  assert.equal(next.disabled,true);
  next.onclick();
  assert.equal(track.enabled,true);
  await frames(state,6,.04);
  assert.equal(next.disabled,false);
  next.onclick();next.onclick();
  assert.equal(track.enabled,false);
  assert.equal(next.disabled,true);
  await flush();
  assert.deepEqual(state.submitted,['I built APIs.']);
  assert.equal(voice.stage,'speaking');
  assert.equal(element('live-answer').hidden,true);
  assert.equal(element('live-transcript').textContent,'');
  voice.stop();
});

test('long speech displays a provisional draft while the original recorder keeps running',async()=>{
  const {voice,state,context,element}=harness();
  mockTranscripts(context,['I built an A P I','I built an API in Python.']);
  await voice.start();voice.audio.onended();
  const recorder=voice.recorder;
  await frames(state,36,i=>i%4 ? .08 : .003);
  assert.equal(voice.recorder,recorder);
  assert.equal(element('live-transcript').textContent,'I built an A P I');
  assert.equal(state.transcript,'');
  assert.deepEqual(state.submitted,[]);
  element('voice-next').onclick();
  await flush();
  assert.deepEqual(state.submitted,['I built an API in Python.']);
  voice.audio.onended();
  assert.doesNotMatch(element('live-transcript').textContent,/API|built/);
  voice.stop();
});

test('rolling drafts start early, revise overlap and never submit a preview',async()=>{
  const {voice,state,context,element}=harness();
  let worklet;
  context.AudioWorkletNode=class {
    constructor(){this.port={close(){this.closed=true;}};worklet=this;}
  };
  await voice.start();
  voice.captionReady=true;
  voice.context.sampleRate=48000;
  const requests=[];
  const replies=['I built a', 'I built a React dashboard.', 'My complete answer.'];
  context.fetch=async (_path,opts)=>{
    requests.push(opts);
    return {ok:true,json:async()=>({text:replies.shift(),retry:false})};
  };
  voice.audio.onended();
  const original=voice.recorder;
  worklet.port.onmessage({data:new Float32Array(48000*2).fill(.1)});
  await frames(state,20,i=>i%4 ? .08 : .003);
  assert.equal(requests.length,1);
  assert.equal(requests[0].headers['X-Cadence-Preview'],'1');
  assert.equal(requests[0].body.type,'audio/wav');
  const wav=new DataView(await requests[0].body.arrayBuffer());
  assert.equal(wav.getUint32(24,true),16000);
  assert.equal(wav.getUint32(40,true),64000);
  assert.equal(element('live-transcript').textContent,'I built a');
  worklet.port.onmessage({data:new Float32Array(48000*5).fill(.2)});
  await frames(state,15,i=>i%4 ? .08 : .003);
  assert.equal(requests[1].body.size,44+6*16000*2);
  assert.equal(element('live-transcript').textContent,'I built a React dashboard.');
  assert.equal(voice.recorder,original);
  assert.deepEqual(state.submitted,[]);
  voice.finishAnswer();await flush();
  assert.equal(worklet.port.closed,true);
  assert.deepEqual(state.submitted,['My complete answer.']);
  voice.stop();
});

test('switching captions off aborts drafts but keeps Next and the final recording',async()=>{
  const {voice,state,context,element}=harness();
  await voice.start();voice.audio.onended();
  let signal, resolve;
  context.fetch=(_,options)=>new Promise(done=>{resolve=done; signal=options.signal;});
  await frames(state,38,i=>i%4 ? .08 : .003);
  assert.equal(element('live-transcript').textContent,'Preparing live captions…');
  element('captions').value='off';
  voice.changeCaptions();voice.controls(false);
  assert.equal(signal.aborted,true);
  assert.equal(element('caption-copy').hidden,true);
  assert.equal(element('voice-next').disabled,false);
  resolve({ok:true,json:async()=>({text:'Outdated draft',retry:false})});
  await flush();
  assert.equal(element('live-transcript').textContent,'');
  mockTranscripts(context,['The actual answer.']);
  voice.finishAnswer();await flush();
  assert.deepEqual(state.submitted,['The actual answer.']);
  voice.stop();
});

test('disabled captions make no preview request and can be enabled during an answer',async()=>{
  const {voice,state,context,element}=harness();
  element('captions').value='off';
  await voice.start();voice.audio.onended();
  let previews=0;
  context.fetch=async(_path,opts)=>{
    if(opts.headers['X-Cadence-Preview']) previews++;
    return {ok:true,json:async()=>({text:'Testing a draft',retry:false})};
  };
  await frames(state,45,i=>i%4 ? .08 : .003);
  assert.equal(previews,0);
  element('captions').value='large';
  voice.changeCaptions();voice.controls(false);
  await frames(state,36,i=>i%4 ? .08 : .003);
  assert.equal(previews,1);
  assert.match(element('caption-label').textContent,/Draft/);
  assert.equal(element('live-transcript').textContent,'Testing a draft');
  voice.stop();
});

test('the selected input and interviewer speed are applied during voice startup',async()=>{
  const {voice,element,context}=harness();
  const capture=context.navigator.mediaDevices.getUserMedia;
  let options;
  context.navigator.mediaDevices.getUserMedia=async opts=>{options=opts;return capture();};
  element('mic-input').value='headset';
  element('voice-speed').value='1.15';
  await voice.start();
  assert.equal(options.audio.deviceId.exact,'headset');
  assert.ok(options.audio.echoCancellation && options.audio.noiseSuppression);
  assert.equal(voice.audio.playbackRate,1.15);
  assert.equal(element('voice-start').hidden,true);
  voice.stop();
  assert.equal(element('voice-start').hidden,false);
});

test('Next flushes continued speech after a pending transcript in the correct order',async()=>{
  const {voice,state,context,element,track}=harness();
  await voice.start();voice.audio.onended();
  let resolve;
  context.fetch=()=>new Promise(done=>resolve=done);
  await answerByVoice(state);
  await frames(state,6,.05);
  element('voice-next').onclick();
  assert.equal(voice.stage,'transcribing');
  assert.equal(track.enabled,false);
  mockTranscripts(context,['then checked it.']);
  resolve({ok:true,json:async()=>({text:'I built it',retry:false})});
  await flush();
  assert.deepEqual(state.submitted,['I built it then checked it.']);
  voice.stop();
});

test('Next uses a visible paused transcript without sending the silent tail or bypassing review',async()=>{
  const {voice,state,context,element}=harness();
  element('review-speech').checked=true;
  mockTranscripts(context,['I started with…']);
  await voice.start();voice.audio.onended();
  await frames(state,6,.05);
  await frames(state,13);
  assert.equal(element('live-transcript').textContent,'I started with…');
  element('voice-next').onclick();
  await flush();
  assert.equal(voice.stage,'review');
  assert.equal(state.transcript,'I started with…');
  assert.deepEqual(state.submitted,[]);
  voice.stop();
});

test('a late preview never overwrites the completed answer or the next turn',async()=>{
  const {voice,state,context,element}=harness();
  await voice.start();voice.audio.onended();
  let resolve,signal;
  context.fetch=(_,options)=>new Promise(done=>{resolve=done;signal=options.signal;});
  await frames(state,40,i=>i%4 ? .08 : .003);
  mockTranscripts(context,['My final answer.']);
  element('voice-next').onclick();
  await flush();
  assert.equal(signal.aborted,true);
  voice.audio.onended();
  resolve({ok:true,json:async()=>({text:'old preview',retry:false})});
  await flush();
  assert.doesNotMatch(element('live-transcript').textContent,/old preview/);
  assert.deepEqual(state.submitted,['My final answer.']);
  voice.stop();
});

test('isolated background clicks do not hold a finished answer open',async()=>{
  const {voice,state}=harness();
  await voice.start();voice.audio.onended();
  await frames(state,5,.06);
  await frames(state,30,i=>i%5===4 ? .022 : 0);
  assert.deepEqual(state.submitted,['I built APIs.']);
  voice.stop();
});

test('a browser without simultaneous recorders still transcribes and advances on pause',async()=>{
  const {voice,state,context,element}=harness();
  const Recorder=context.MediaRecorder;
  let count=0;
  context.MediaRecorder=class extends Recorder {
    constructor(...args) {
      super(...args);
      if (++count===2) throw Error('Preview unavailable');
    }
  };
  await voice.start();voice.audio.onended();
  await frames(state,41,i=>i%4 ? .08 : .003);
  assert.deepEqual(state.submitted,[]);
  await frames(state,13);
  assert.equal(element('live-transcript').textContent,'I built APIs.');
  await frames(state,15);
  assert.deepEqual(state.submitted,['I built APIs.']);
  voice.stop();
});

test('Next during pending recognition waits for the full recording without retranscribing silence',async()=>{
  const {voice,state,context,track,element}=harness();
  await voice.start();voice.audio.onended();
  let resolve,calls=0;
  context.fetch=()=>new Promise(done=>{calls++;resolve=done;});
  await answerByVoice(state);
  element('voice-next').onclick();
  element('voice-next').onclick();
  assert.equal(voice.stage,'transcribing');
  assert.equal(track.enabled,false);
  assert.deepEqual(state.submitted,[]);
  mockTranscripts(context,[]);
  resolve({ok:true,json:async()=>({text:'Complete answer.',retry:false})});
  await flush();
  assert.equal(calls,1);
  assert.deepEqual(state.submitted,['Complete answer.']);
  voice.stop();
});

test('continued speech while recognition is pending becomes one answer',async()=>{
  const {voice,state,context,track}=harness();
  await voice.start();voice.audio.onended();
  let resolve;
  context.fetch=()=>new Promise(done=>resolve=done);
  await answerByVoice(state);
  assert.equal(track.enabled,true);
  await frames(state,5,.035);
  resolve({ok:true,json:async()=>({text:'I built the report.',retry:false})});
  await flush();
  assert.deepEqual(state.submitted,[]);
  mockTranscripts(context,['I checked the totals.']);
  await frames(state,32);
  assert.deepEqual(state.submitted,['I built the report. I checked the totals.']);
  assert.equal(track.enabled,false);
  voice.stop();
});

test('unfinished sentence gets thinking time and resumed speech cancels the boundary',async()=>{
  const {voice,state,context}=harness();
  mockTranscripts(context,['I chose this because…','it was easier to maintain.']);
  await voice.start();voice.audio.onended();
  await answerByVoice(state);await frames(state,12);
  assert.equal(voice.stage,'listening');
  assert.deepEqual(state.submitted,[]);
  await frames(state,5,.1);await frames(state,40);
  assert.deepEqual(state.submitted,['I chose this because… it was easier to maintain.']);
  voice.stop();
});

test('more thinking time neither consumes a turn nor delays the actual answer',async()=>{
  const {voice,state,context}=harness();
  mockTranscripts(context,['Give me a moment.','I would ask the customer.']);
  await voice.start();voice.audio.onended();
  await answerByVoice(state);await frames(state,20);
  assert.deepEqual(state.submitted,[]);
  await frames(state,5,.05);await frames(state,36);
  assert.deepEqual(state.submitted,['I would ask the customer.']);
  voice.stop();
});

test('standalone voice stop ends capture without submitting an answer',async()=>{
  const {voice,state,context,track}=harness();
  mockTranscripts(context,['Please stop voice.']);
  await voice.start();voice.audio.onended();
  await answerByVoice(state);
  assert.deepEqual(state.submitted,[]);
  assert.equal(voice.active,false);
  assert.equal(track.stopped,true);
});

test('time limit during pending recognition keeps both pieces in order for review',async()=>{
  const {voice,state,context,track}=harness();
  await voice.start();voice.audio.onended();
  let resolve;
  context.fetch=()=>new Promise(done=>resolve=done);
  await answerByVoice(state);
  await frames(state,4,.06);
  state.now=119000;state.tick();
  assert.equal(track.enabled,false);
  assert.equal(voice.recorder,null);
  mockTranscripts(context,['my second point']);
  resolve({ok:true,json:async()=>({text:'My first point and',retry:false})});
  await flush();
  assert.equal(voice.stage,'review');
  assert.equal(state.transcript,'My first point and my second point');
  assert.deepEqual(state.submitted,[]);
  voice.stop();
});

test('extra thinking time is automatic and does not require confirmation',async()=>{
  const {voice,state,element}=harness();
  element('voice-pause').value='relaxed';
  await voice.start();voice.audio.onended();
  await answerByVoice(state);
  assert.deepEqual(state.submitted,[]);
  await frames(state,16);
  assert.equal(state.submitted.length,1);
  voice.stop();
});

test('speech cut by recording limit stays available for correction',async()=>{
  const {voice,state,track}=harness();
  await voice.start();voice.audio.onended();
  await frames(state,4,.07);
  state.now=119000;state.tick();await flush();
  assert.equal(voice.stage,'review');
  assert.equal(track.enabled,false);
  assert.equal(state.transcript,'I built APIs.');
  assert.deepEqual(state.submitted,[]);
  voice.stop();
});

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

test('both document editors accept 10,000 characters and preserve longer drafts for editing',async()=>{
  const {context,element}=microphonePreview();
  await flush();
  element('editor').showModal=()=>{};
  for(const id of ['resume','description']){
    const field=element(id);
    field.focus=()=>{};
    const text='a'.repeat(9999)+'🚀';
    context.editDocument(id,{text});
    assert.equal(element('count').textContent,'10,000 / 10,000 characters');
    assert.equal(element('save-doc').disabled,false);
    field.value+='x';
    field.oninput();
    assert.equal(element('save-doc').disabled,true);
    assert.equal(field.value,text+'x');
    field.value=text;
    field.oninput();
    assert.equal(element('save-doc').disabled,false);
  }
});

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
      clarifications:[{source:'RESUME',quote:'Led <project>',answer_number:1,
        answer_quote:'I observed.',asked:2,response:'I reviewed notes.'}],
      practice:{question_number:1,prompt:'What was your own role?'}}
  })});
  await context.showReview();
  assert.doesNotMatch(element('review-body').textContent,/Could not load/);
  assert.equal(rendered.filter(([tag,text])=>tag==='blockquote'&&text===answer).length,2);
  assert.ok(rendered.some(([tag,text])=>tag==='td'&&text==='Q1'));
  assert.ok(rendered.some(([tag,text])=>tag==='blockquote'&&text==='Led <project>'));
  assert.ok(rendered.some(([tag,text])=>tag==='blockquote'&&text==='I reviewed notes.'));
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

test('very quiet speech after silence enables Next and advances hands-free',async()=>{
  for (const manual of [false,true]) {
    const {voice,state,element}=harness();
    await voice.start();voice.audio.onended();
    await frames(state,45);
    assert.match(element('voice-status').textContent,/No sound yet/);
    assert.equal(element('voice-next').disabled,true);
    await frames(state,9,i=>[.00022,.00045,.00027][i%3]);
    assert.ok(element('mic-level').value > .1);
    assert.equal(element('voice-next').disabled,false);
    if (manual) {element('voice-next').onclick();await flush();}
    else await frames(state,25);
    assert.deepEqual(state.submitted,['I built APIs.']);
    voice.stop();
  }
});

test('steady quiet hum and isolated peaks cannot trigger transcription',async()=>{
  const {voice,state,element,context}=harness();
  await voice.start();voice.audio.onended();
  let calls=0;
  context.fetch=async()=>{calls++;throw Error('Unexpected audio upload');};
  await frames(state,12);
  await frames(state,45,.00035);
  await frames(state,12);
  await frames(state,1,.0006);
  await frames(state,40);
  assert.equal(element('voice-next').disabled,true);
  assert.equal(calls,0);
  assert.deepEqual(state.submitted,[]);
  voice.stop();
});

test('microphone test recognises variable quiet input without uploading it',async()=>{
  const {context,state,element}=microphonePreview();
  await flush();
  let calls=0;
  context.fetch=async()=>{calls++;throw Error('Unexpected upload');};
  await context.testMicrophone();
  await frames(state,12);
  await frames(state,12,i=>[.00022,.00045,.00027][i%3]);
  assert.match(element('test-status').textContent,/Quiet input detected/);
  assert.ok(element('test-level').value>.1);
  state.timeout();
  assert.equal(calls,0);
});

test('soft short replies reach recognition without a button',async()=>{
  const {voice,state}=harness();
  await voice.start();voice.audio.onended();
  await frames(state,2,.0015);
  await frames(state,20);
  assert.equal(voice.stage,'speaking');
  assert.equal(state.submitted.length,1);
  voice.stop();
});

test('failed submission and corrected answer keep quick mode and play automatically',async()=>{
  const {voice,element,track,state}=harness();element('voice-mode').value='quick';
  const requests=[];
  voice.submitAnswer=async (answer,mode)=>{requests.push([answer,mode]);return requests.length===2;};
  await voice.start();voice.audio.onended();await answerByVoice(state);await flush();
  assert.equal(voice.stage,'review');assert.equal(track.enabled,false);
  await voice.respond('Corrected answer',voice.epoch);
  assert.deepEqual(requests,[['I built APIs.','quick'],['Corrected answer','quick']]);
  assert.equal(voice.stage,'speaking');voice.audio.onended();assert.equal(track.enabled,true);voice.stop();
});

test('a brief sound reaches recognition instead of hanging or being discarded', async()=>{
  const {voice,state,context}=harness(); await voice.start(); voice.audio.onended();
  context.fetch=async path=>({ok:true,blob:async()=>new Blob(['wave']),json:async()=>({text:'',retry:true,message:'Please repeat.'})});
  state.level=.1; state.now=100;state.tick();state.now=200;state.tick();
  state.level=0;state.now=5300;state.tick();await flush();await frames(state,1);
  assert.equal(voice.stage,'speaking');assert.equal(state.submitted.length,0);voice.stop();
});
test('speech during a brief pause stays in the same recording',async()=>{
  const {voice,state}=harness();
  await voice.start();voice.audio.onended();
  const recorder=voice.recorder;
  await frames(state,6,.1);await frames(state,8);await frames(state,5,.04);
  assert.equal(voice.recorder,recorder);
  assert.deepEqual(state.submitted,[]);
  await frames(state,22);
  assert.equal(state.submitted.length,1);
  voice.stop();
});

test('question plays with microphone disabled, then recording starts', async()=>{
  const {voice,track}=harness(); await voice.start();
  assert.equal(voice.stage,'speaking'); assert.equal(track.enabled,false);
  voice.audio.onended(); assert.equal(voice.stage,'listening'); assert.equal(track.enabled,true);
  voice.stop(); assert.equal(track.stopped,true);
});
test('an interrupted recording never submits a partial answer',async()=>{
  const {voice,track,state}=harness();
  await voice.start();voice.audio.onended();
  voice.recorder.stop();
  await flush();
  assert.equal(voice.stage,'review');
  assert.equal(track.enabled,false);
  assert.equal(state.tick,null);
  assert.deepEqual(state.submitted,[]);
  voice.stop();
});
test('stalled recognition returns to review with the microphone muted',async()=>{
  const {voice,context,state,track}=harness();
  await voice.start();voice.audio.onended();
  context.fetch=(_,options)=>new Promise((resolve,reject)=>{
    options.signal.addEventListener('abort',()=>reject(Error('cancelled')));
  });
  await answerByVoice(state);
  assert.equal(state.wait,90000);
  state.deadline();await flush();
  assert.equal(voice.stage,'review');
  assert.equal(track.enabled,false);
  assert.deepEqual(state.submitted,[]);
  voice.stop();
});
test('blocked local storage still supports retrying the same answer',async()=>{
  const {context}=microphonePreview();
  context.crypto=require('node:crypto').webcrypto;
  vm.runInContext("session={id:'test'}",context);
  const id=context.requestFor('one');
  assert.equal(context.requestFor('one'),id);
  context.forgetRequest('one');
  assert.notEqual(context.requestFor('one'),id);
});
test('history deletion needs confirmation and sends the displayed version',async()=>{
  const {context,element}=microphonePreview();
  await flush();
  let calls=0,removed=false;
  element('history').selectedOptions=[{text:'Synthetic interview',value:'abc',dataset:{version:'6'},remove(){removed=true;}}];
  context.fetch=async (path,opts)=>{
    calls++;
    assert.equal(path,'/api/sessions/abc');
    assert.equal(opts.method,'DELETE');
    assert.equal(opts.headers['If-Match'],'"6"');
    return {ok:true,json:async()=>({deleted:true})};
  };
  context.window.confirm=()=>false;
  await context.deleteInterview();
  assert.equal(calls,0);
  context.window.confirm=()=>true;
  await context.deleteInterview();
  assert.equal(calls,1);
  assert.equal(removed,true);
});
test('automatic endpoint submits recognized speech and speaks the next question', async()=>{
  const {voice,state}=harness(); await voice.start(); voice.audio.onended(); await answerByVoice(state); await flush();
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
  for(let i=0;i<3;i++){voice.audio.onended();await answerByVoice(state);await flush();}
  assert.deepEqual(spoken,Array(3).fill(state.session.messages[0].content));
  assert.equal(voice.stage,'review');
  assert.deepEqual(state.submitted,[]);
  voice.stop();
});

test('opt-in transcript review keeps the microphone muted until a corrected answer is sent',async()=>{
  const {voice,element,state,context,track}=harness();
  element('review-speech').checked=true;
  context.fetch=async()=>({ok:true,blob:async()=>new Blob(['audio']),json:async()=>({text:'I saved 14, 2%.',retry:false})});
  await voice.start();voice.audio.onended();await answerByVoice(state);await flush();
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
  await voice.start();voice.audio.onended();await answerByVoice(state);await flush();
  assert.deepEqual(state.submitted,[text]);
  voice.stop();
});

test('stop voice cancels a pending microphone permission response', async()=>{
  const {voice,context,track}=harness(); let grant;
  context.navigator.mediaDevices.getUserMedia=()=>new Promise(resolve=>grant=resolve);
  const starting=voice.start(); voice.stop(); grant({getTracks:()=>[track]}); await starting;
  assert.equal(voice.active,false); assert.equal(track.stopped,true);
});
test('stop voice prevents stale transcription from submitting an answer', async()=>{
  const {voice,state,context}=harness(); await voice.start(); voice.audio.onended(); let reply;
  context.fetch=()=>new Promise(resolve=>reply=resolve);
  await answerByVoice(state); voice.stop(); reply({ok:true,json:async()=>({text:'stale',retry:false})}); await flush();
  assert.equal(state.submitted.length,0); assert.equal(voice.stage,'idle');
});
test('unclear audio asks for a repeat once without submitting it', async()=>{
  const {voice,state,context}=harness(); await voice.start(); voice.audio.onended();
  context.fetch=async path=>({ok:true,blob:async()=>new Blob(['wave']),json:async()=>({text:'',retry:true,message:'Please repeat.'})});
  await answerByVoice(state); await flush(); assert.equal(voice.stage,'speaking'); assert.equal(state.submitted.length,0);
  voice.audio.onended(); await answerByVoice(state); await flush(); assert.equal(voice.stage,'review');
  assert.equal(voice.active,true);assert.equal(state.submitted.length,0);
  await voice.respond('Corrected response',voice.epoch);
  assert.deepEqual(state.submitted,['Corrected response']);assert.equal(voice.stage,'speaking');
  voice.audio.onended();assert.equal(voice.stage,'listening');voice.stop();
});
test('silence timeout releases the microphone without consuming the question', async()=>{
  const {voice,state,track}=harness(); await voice.start(); voice.audio.onended();
  assert.equal(voice.stage,'listening'); state.now=36000; state.tick();assert.equal(state.submitted.length,0);
  assert.equal(voice.active,false); assert.equal(track.stopped,true);
});
test('end-of-answer pause submits once; completion ends recording', async()=>{
  const {voice,state}=harness(); await voice.start(); voice.audio.onended();
  state.level=0.1; for(let i=0;i<5;i++){state.now+=100;state.tick();}
  state.level=0;state.now+=5100;state.tick();await flush();await frames(state,1);
  assert.equal(state.submitted.length,1);
  state.session.status='completed'; voice.audio.onended(); assert.equal(voice.active,false);
});
