/* Local speech endpoints only. No browser/cloud speech recognition service. */
class InterviewVoice {
  constructor({getSession, submitAnswer, onChange, onTranscript}) {
    Object.assign(this, {getSession, submitAnswer, onChange, onTranscript});
    this.active = false; this.ready = false; this.stage = 'idle'; this.epoch = 0;
    this.audio = new Audio();
    this.ui('voice-start').onclick = () => this.start();
    this.ui('voice-stop').onclick = () => this.stop('Voice paused. Click Start voice conversation to resume.');
    this.ui('voice-finish').onclick = () => this.finish();
    this.ui('voice-interrupt').onclick = () => this.interrupt();
    window.addEventListener('pagehide', () => this.stop());
    document.addEventListener('visibilitychange', () => {
      if (document.hidden && this.active) this.stop('Voice paused because the tab is hidden.');
    });
  }
  ui(id) { return document.getElementById(id); }
  update(message) {
    if (message) this.ui('voice-status').textContent = message;
    this.onChange();
  }
  controls(busy) {
    this.ui('voice-start').disabled = busy || this.active || !this.ready || this.getSession()?.status !== 'active' || !!this.getSession()?.pending_turn;
    this.ui('voice-stop').disabled = !this.active;
    this.ui('voice-finish').disabled = this.stage !== 'listening';
    this.ui('voice-interrupt').disabled = this.stage !== 'speaking';
  }
  async check() {
    try {
      const response = await fetch('/api/voice/status');
      if (!response.ok) throw Error('Cannot check local voice availability');
      const data = await response.json();
      this.ready = data.ready && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== 'undefined';
      this.update(this.ready ? 'Ready. Start an interview, then enable voice conversation.' : data.ready ? 'This browser does not support microphone recording. Use a current Chrome or Edge browser on localhost.' : data.message);
    } catch (error) { this.update(error.message); }
  }
  async start() {
    if (this.active || !this.ready || this.getSession()?.status !== 'active') return;
    this.active = true; this.recognitionRetries = 0; const epoch = ++this.epoch;
    this.stage = 'permission'; this.update('Allow microphone access to start.');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}});
      if (!this.current(epoch)) { stream.getTracks().forEach(t => t.stop()); return; }
      this.stream = stream;
      this.stream.getTracks().forEach(t => { t.enabled = false; t.onended = () => this.stop('Microphone disconnected. Reconnect it and start voice again.'); });
      this.context = new AudioContext(); await this.context.resume();
      if (!this.current(epoch)) return;
      this.source = this.context.createMediaStreamSource(stream);
      this.analyser = this.context.createAnalyser(); this.analyser.fftSize = 2048;
      this.source.connect(this.analyser);
      await this.speak(this.getSession().messages.at(-1).content, epoch);
    } catch (error) { if (this.current(epoch)) this.stop(`Could not start voice: ${error.message}`); }
  }
  current(epoch) { return this.active && epoch === this.epoch; }
  async speak(text, epoch) {
    if (!this.current(epoch)) return;
    this.stage = 'preparing'; this.update('Preparing the interviewer voice...');
    this.stream.getAudioTracks().forEach(t => t.enabled = false);
    try {
      this.request = new AbortController();
      const response = await fetch('/api/voice/speak', {method: 'POST', signal: this.request.signal, headers: {'Content-Type': 'application/json'}, body: JSON.stringify({text})});
      if (!response.ok) throw Error((await response.json()).error || 'Speech generation failed');
      const blob = await response.blob();
      if (!this.current(epoch)) return;
      this.releaseAudio(); this.audioUrl = URL.createObjectURL(blob); this.audio.src = this.audioUrl;
      this.audio.onended = () => {
        if (!this.current(epoch)) return;
        this.releaseAudio();
        if (this.getSession().status === 'active') this.listen(epoch);
        else this.stop('Interview complete. Your answers are saved for review.');
      };
      this.audio.onerror = () => { if (this.current(epoch)) this.stop('Could not play speech. Start voice again to replay the question.'); };
      this.stage = 'speaking'; this.update('Interviewer speaking...');
      await this.audio.play();
    } catch (error) { if (this.current(epoch)) this.stop(`Voice paused: ${error.message}. Start voice again to retry.`); }
  }
  listen(epoch) {
    if (!this.current(epoch)) return;
    try {
      this.stream.getAudioTracks().forEach(t => t.enabled = true);
      const mimeType = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'].find(t => MediaRecorder.isTypeSupported(t));
      const recorder = new MediaRecorder(this.stream, mimeType ? {mimeType} : undefined);
      this.recorder = recorder; this.chunks = []; this.bytes = 0;
      recorder.ondataavailable = e => {
        if (!this.current(epoch) || !e.data.size) return;
        this.chunks.push(e.data); this.bytes += e.data.size;
        if (this.bytes > 20 * 1024 * 1024) this.stop('Recording exceeded 20 MB. Please try a shorter answer.');
      };
      recorder.onerror = () => this.stop('Microphone recording failed. Start voice again to retry.');
      recorder.onstop = () => {
        if (this.current(epoch)) this.process(new Blob(this.chunks, {type: recorder.mimeType}), epoch);
      };
      this.started = performance.now(); this.lastSpeech = this.started; this.speechFrames = 0;
      this.stage = 'listening'; recorder.start(250);
      this.update('Listening. Speak your answer, then pause or click Finish answer.');
      const samples = new Float32Array(this.analyser.fftSize);
      this.timer = setInterval(() => {
        if (!this.current(epoch) || this.stage !== 'listening') return;
        this.analyser.getFloatTimeDomainData(samples);
        const rms = Math.sqrt(samples.reduce((sum, v) => sum + v * v, 0) / samples.length);
        this.ui('mic-level').value = Math.min(1, rms * 8);
        const now = performance.now(), pause = Number(this.ui('voice-pause').value);
        if (rms > 0.015) { this.lastSpeech = now; this.speechFrames++; }
        if (now - this.started >= 119000 || (pause > 0 && this.speechFrames >= 5 && now - this.lastSpeech >= pause)) this.finish();
        else if (this.speechFrames === 0 && now - this.started > 20000) this.stop('No speech detected. Check your microphone and start voice again.');
      }, 100);
    } catch (error) { this.stop(`Recording failed: ${error.message}`); }
  }
  finish() {
    if (!this.active || this.stage !== 'listening') return;
    clearInterval(this.timer); this.ui('mic-level').value = 0;
    this.stage = 'transcribing'; this.update('Listening finished. Transcribing locally...');
    this.recorder.stop(); this.stream.getAudioTracks().forEach(t => t.enabled = false);
  }
  async process(blob, epoch) {
    try {
      this.request = new AbortController();
      const response = await fetch('/api/voice/transcribe', {method: 'POST', signal: this.request.signal, headers: {'Content-Type': blob.type || 'application/octet-stream'}, body: blob});
      if (!response.ok) throw Error((await response.json()).error || 'Transcription failed');
      const result = await response.json();
      if (!this.current(epoch)) return;
      this.onTranscript(result.text);
      if (result.retry) {
        if (++this.recognitionRetries <= 1) {
          await this.speak(result.message || 'I could not hear that clearly. Please repeat your answer.', epoch);
          return;
        }
        this.ui('text-fallback').open = true;
        this.stop(`${result.message} No answer was submitted. Start voice again to repeat, or correct the transcript below.`);
        return;
      }
      this.recognitionRetries = 0;
      this.stage = 'thinking'; this.update('Answer heard. The interviewer is preparing the next question...');
      const success = await this.submitAnswer(result.text);
      if (!this.current(epoch)) return;
      if (!success) { this.stop('Could not prepare the next question. Your transcript is retained below; retry Send answer or start voice again.'); this.ui('text-fallback').open = true; return; }
      await this.speak(this.getSession().messages.at(-1).content, epoch);
    } catch (error) { if (this.current(epoch)) this.stop(`Voice paused: ${error.message}. No new answer was submitted.`); }
  }
  interrupt() {
    if (!this.active || this.stage !== 'speaking') return;
    this.releaseAudio(); this.listen(this.epoch);
  }
  releaseAudio() {
    this.audio.onended = null; this.audio.onerror = null; this.audio.pause();
    this.audio.removeAttribute('src');
    if (this.audioUrl) URL.revokeObjectURL(this.audioUrl);
    this.audioUrl = null;
  }
  stop(message) {
    this.active = false; this.epoch++; this.stage = 'idle';
    clearInterval(this.timer); this.request?.abort(); this.releaseAudio();
    if (this.recorder?.state === 'recording') { this.recorder.onstop = null; this.recorder.stop(); }
    this.stream?.getTracks().forEach(t => { t.onended = null; t.stop(); }); this.stream = null;
    this.source?.disconnect();
    if (this.context && this.context.state !== 'closed') this.context.close().catch(() => {});
    this.chunks = []; this.ui('mic-level').value = 0; this.update(message);
  }
}
