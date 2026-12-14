/* Local speech endpoints only. No browser/cloud speech recognition service. */
class InterviewVoice {
  constructor({getSession, submitAnswer, onChange, onTranscript}) {
    Object.assign(this, {getSession, submitAnswer, onChange, onTranscript});
    this.active = false; this.ready = false; this.stage = 'idle'; this.epoch = 0;
    this.audio = new Audio();
    this.ui('voice-start').onclick = () => this.start();
    this.ui('voice-stop').onclick = () => this.stop('Voice paused. Click Start voice to resume.');
    this.ui('voice-finish').onclick = () => this.finish();
    this.ui('voice-interrupt').onclick = () => this.interrupt();
    this.ui('voice-again').onclick = () => {
      if (this.active && this.stage === 'review' && !this.getSession().pending_turn) {
        this.recognitionRetries = 0;
        this.onTranscript('');
        this.listen(this.epoch);
      }
    };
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
    this.ui('voice-again').hidden = this.stage !== 'review' || !!this.getSession()?.pending_turn;
    this.ui('voice-start').disabled = busy || this.active || !this.ready || this.getSession()?.status !== 'active' || !!this.getSession()?.pending_turn;
    this.ui('voice-stop').disabled = !this.active;
    this.ui('voice-finish').disabled = this.stage !== 'listening';
    this.ui('voice-interrupt').disabled = this.stage !== 'speaking' || this.getSession()?.status !== 'active';
  }
  async check() {
    try {
      const response = await fetch('/api/voice/status');
      if (!response.ok) throw Error('Cannot check local voice availability');
      const data = await response.json();
      this.ready = data.ready && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== 'undefined';
      this.checked = true;
      if (this.ready) this.ui('voice-status').textContent = '';
      this.update(this.ready ? '' : data.ready ? 'Microphone recording needs a supported browser on HTTPS or localhost. You can still type answers.' : data.message);
    } catch (error) { this.checked = true; this.update(error.message); }
  }
  async start(savedAnswer) {
    if (this.active || !this.ready || this.getSession()?.status !== 'active') return;
    this.active = true; this.recognitionRetries = 0; this.replays = 0; const epoch = ++this.epoch;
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
      if (savedAnswer) await this.respond(savedAnswer, epoch);
      else await this.speak(this.getSession().messages.at(-1).content, epoch);
    } catch (error) { if (this.current(epoch)) this.stop(`Could not start voice: ${error.message}`); }
  }
  current(epoch) { return this.active && epoch === this.epoch; }
  async speak(text, epoch) {
    if (!this.current(epoch)) return;
    this.stage = 'preparing'; this.update('Preparing the interviewer voice...');
    this.stream.getAudioTracks().forEach(t => t.enabled = false);
    try {
      this.request = new AbortController();
      const prepare = this.ui('voice-mode').value === 'quick' ? this.getSession().id : undefined;
      const response = await fetch('/api/voice/speak', {method: 'POST', signal: this.request.signal, headers: {'Content-Type': 'application/json'}, body: JSON.stringify({text,prepare})});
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
      this.audio.onerror = () => {
        if (!this.current(epoch)) return;
        this.releaseAudio();
        if (this.getSession().status === 'active') this.review('Audio unavailable. Read the question and record or type your answer.');
        else this.stop('Interview complete. Closing audio unavailable.');
      };
      this.stage = 'speaking'; this.update('Interviewer speaking...');
      await this.audio.play();
      if (this.current(epoch) && this.finishedAt != null) {
        const elapsed = (performance.now() - this.finishedAt) / 1000;
        this.ui('voice-timing').textContent = 'Last response started ' + elapsed.toFixed(1) + ' s after submission.';
        this.finishedAt = null;
      }
    } catch (error) {
      if (this.current(epoch) && this.stage !== 'listening') {
        this.releaseAudio();
        if (this.getSession().status === 'active') this.review('Playback failed. Read the question and choose Record again or type your answer.');
        else this.stop('Interview complete. Closing audio unavailable.');
      }
    }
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
      recorder.onerror = () => {
        if (this.current(epoch) && this.recorder === recorder)
          this.stop('Microphone recording failed. Start voice again to retry.');
      };
      recorder.onstop = () => {
        if (this.current(epoch)) this.process(new Blob(this.chunks, {type: recorder.mimeType}), epoch);
      };
      this.started = performance.now(); this.lastSpeech = this.started;
      const levels = [];
      let talking = false, hits = 0, lastHit = -Infinity;
      this.stage = 'listening'; recorder.start(250);
      this.update('Listening. Speak your answer, then pause or click Finish answer.');
      const samples = new Float32Array(this.analyser.fftSize);
      this.timer = setInterval(() => {
        if (!this.current(epoch) || this.stage !== 'listening') return;
        this.analyser.getFloatTimeDomainData(samples);
        const rms = Math.sqrt(samples.reduce((sum, v) => sum + v * v, 0) / samples.length);
        this.ui('mic-level').value = Math.min(1, Math.sqrt(rms * 5));
        const now = performance.now(), pause = Number(this.ui('voice-pause').value);
        // Estimate room noise from low-energy frames. Steady hum alone should
        // not keep resetting the timer. Whisper checks the whole recording.
        levels.push(rms);
        if (levels.length > 30) levels.shift();
        const floor = levels.length < 10 ? 0 : [...levels].sort((a,b)=>a-b)[Math.floor(levels.length*.15)];
        if (rms > Math.max(.0008, floor * 1.8)) {
          hits = now - lastHit <= 300 ? hits + 1 : 1;
          lastHit = now;
          if (hits >= 2) talking = true;
          if (talking) this.lastSpeech = now;
        }
        const quiet = now - this.lastSpeech;
        if (!talking && now - this.started >= 20000) this.stop('No sustained speech detected. Check your microphone and start voice again.');
        else if (now - this.started >= 119000 || (pause > 0 && talking && quiet >= pause)) this.finish();
        else this.ui('voice-status').textContent = !talking ? 'Listening. Start speaking within ' + Math.ceil((20000-now+this.started)/1000) + ' s.'
          : pause && quiet >= 500 ? 'Sending in ' + Math.ceil((pause-quiet)/1000) + ' s. Keep speaking to continue.'
          : 'Listening. ' + Math.ceil((119000-now+this.started)/1000) + ' s remaining. Click Finish answer to send now.';
      }, 100);
    } catch (error) { this.stop(`Recording failed: ${error.message}`); }
  }
  finish() {
    if (!this.active || this.stage !== 'listening') return;
    this.finishedAt = performance.now();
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
      // Treat only a standalone request as a command, never a phrase in an answer.
      const command = result.text.trim().replace(/[.,!?]/g,'').replace(/\s+/g,' ');
      if (!result.retry && /^(?:please )?(?:(?:can|could|would) you )?(?:please )?(?:repeat|replay|say) (?:the question|your question|that|it)(?: again)?(?: please)?$/i.test(command)) {
        this.finishedAt = null;
        this.recognitionRetries = 0;
        if (++this.replays > 2) {
          this.review('The question is shown above. Choose Record again or type your answer.');
          return;
        }
        await this.speak(this.getSession().messages.at(-1).content, epoch);
        return;
      }
      this.onTranscript(result.text);
      if (result.text && (this.ui('review-speech')?.checked || result.text.length > 3000)) {
        this.review(result.text.length > 3000
          ? 'Shorten your answer to 3,000 characters or record again.'
          : 'Check names and numbers below. Send your answer when ready, or record again.');
        return;
      }
      if (result.retry) {
        if (++this.recognitionRetries <= 1) {
          await this.speak(result.message || 'I could not hear that clearly. Please repeat your answer.', epoch);
          return;
        }
        this.review('Please correct the transcript below or record your answer again. Voice will continue automatically.');
        return;
      }
      this.recognitionRetries = 0;
      await this.respond(result.text, epoch);
    } catch (error) {
      if (this.current(epoch)) this.review('Transcription failed. Record again or enter the answer below.');
    }
  }
  review(message) {
    this.stage = 'review';
    this.stream?.getAudioTracks().forEach(t => t.enabled = false);
    this.ui('text-fallback').open = true;
    this.update(message);
  }
  async respond(answer, epoch) {
    if (!this.current(epoch)) return;
    if (this.stage === 'review' || this.stage === 'permission') this.finishedAt = performance.now();
    this.stage = 'thinking'; this.update('Preparing the next question...');
    const mode = this.getSession().pending_turn?.voice_mode || this.ui('voice-mode').value;
    try {
      const success = await this.submitAnswer(answer, mode);
      if (!this.current(epoch)) return;
      if (!success) { this.review('Please retry below. Your answer is retained and voice will continue.'); return; }
      this.recognitionRetries = 0;
      this.replays = 0;
      this.ui('text-fallback').open = false;
      await this.speak(this.getSession().messages.at(-1).content, epoch);
    } catch (error) { if (this.current(epoch)) this.review('Unable to continue. Retry your answer below.'); }
  }
  interrupt() {
    if (!this.active || this.stage !== 'speaking' || this.getSession()?.status !== 'active') return;
    this.releaseAudio(); this.listen(this.epoch);
  }
  releaseAudio() {
    this.audio.onended = null; this.audio.onerror = null; this.audio.pause();
    this.audio.removeAttribute('src');
    if (this.audioUrl) URL.revokeObjectURL(this.audioUrl);
    this.audioUrl = null;
  }
  stop(message) {
    this.finishedAt = null;
    this.active = false; this.epoch++; this.stage = 'idle';
    clearInterval(this.timer); this.request?.abort(); this.releaseAudio();
    if (this.recorder?.state === 'recording') { this.recorder.onstop = null; this.recorder.stop(); }
    this.stream?.getTracks().forEach(t => { t.onended = null; t.stop(); }); this.stream = null;
    this.source?.disconnect();
    if (this.context && this.context.state !== 'closed') this.context.close().catch(() => {});
    this.chunks = []; this.ui('mic-level').value = 0; this.update(message);
  }
}
