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
  voice.audio.onended(); voice.finish(); await flush(); assert.equal(voice.active,false);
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
