/* Local speech endpoints only. No browser/cloud speech recognition service. */
// Estimate a likely boundary locally. Only a complete recording is sent to
// Whisper, and only an accepted transcript can advance the interview.
class SpeechGate {
  constructor() {
    this.levels = [];
    this.lastHit = -Infinity;
    this.lastSpeech = -Infinity;
    this.hits = 0;
    this.heard = false;
  }
  sample(rms, now) {
    this.levels.push(rms);
    if (this.levels.length > 35) this.levels.shift();
    const sorted = [...this.levels].sort((a,b)=>a-b);
    const floor = sorted.length < 10 ? 0 : sorted[Math.floor(sorted.length*.1)];
    // Use a lower threshold to hold speech than to start a new phrase.
    const active = rms > Math.max(.0008, floor * (this.heard ? 1.5 : 2));
    if (!active) return 0;
    this.hits = now-this.lastHit <= 250 ? this.hits+1 : 1;
    this.lastHit = now;
    // An isolated click during a pause shouldn't restart the silence timer.
    if (this.hits < 2 && now-this.lastSpeech > 250) return 0;
    const gap = now-this.lastSpeech;
    this.heard = true;
    this.lastSpeech = now;
    return gap;
  }
}

function thinkingRequest(text) {
  const words = text.toLowerCase().replace(/[.,!?]/g,'').trim().replace(/\s+/g,' ');
  return /^(?:please )?(?:(?:give me|i need|(?:can|could) i have) (?:a moment|a second|some time|more time)(?: to think)?|let me think|one moment|just a second|u+h+|u+m+|h+m+)(?: please)?$/.test(words);
}

function soundsUnfinished(text) {
  return /(?:\b(?:and|but|or|because|so|then|when|if|for example|such as|first of all|which|to|the|with|um+|uh+)|[,-]|…|\.{3})[.!?\s]*$/i.test(text);
}

// One value per 25 ms of synthesized interviewer speech. The microphone
// never feeds the avatar mouth, and playback does not wait for animation.
function playbackEnvelope(buffer) {
  const samples = buffer.getChannelData(0);
  const step = Math.max(1, Math.round(buffer.sampleRate / 40));
  const levels = new Float32Array(Math.ceil(samples.length / step));
  for (let i = 0; i < levels.length; i++) {
    const start = step * i, end = Math.min(start + step, samples.length);
    let sum = 0;
    for (let j = start; j < end; j++) sum += Math.abs(samples[j]);
    levels[i] = Math.min(1, 5 * (sum / (end - start)) ** .68);
  }
  return levels;
}

class InterviewVoice {
  constructor({getSession, submitAnswer, onChange, onTranscript}) {
    Object.assign(this, {getSession, submitAnswer, onChange, onTranscript});
    this.active = false; this.ready = false; this.stage = 'idle'; this.epoch = 0;
    this.audio = new Audio();
    this.ui('voice-start').onclick = () => this.start();
    this.ui('voice-next').onclick = () => this.finishAnswer();
    this.ui('voice-stop').onclick = () => this.stop('Microphone off. Start voice to hear the current question again.');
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
    const capturing = this.stage === 'listening' || this.stage === 'transcribing';
    this.ui('live-answer').hidden = !capturing;
    this.ui('voice-next').disabled = busy || !this.canFinish();
    if (!capturing) this.ui('live-transcript').textContent = '';
    this.ui('voice-again').hidden = this.stage !== 'review' || !!this.getSession()?.pending_turn;
    this.ui('voice-start').disabled = busy || this.active || !this.ready || this.getSession()?.status !== 'active' || !!this.getSession()?.pending_turn;
    this.ui('voice-stop').hidden = !this.active;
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
    if (this.active || !this.ready || this.getSession()?.pending_turn || this.getSession()?.status !== 'active') return;
    this.active = true; this.pausePattern = 0; this.recognitionRetries = 0; this.replays = 0; const epoch = ++this.epoch;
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
  async audioRequest(path, options, read, milliseconds, previewController) {
    const controller = previewController || (this.request = new AbortController());
    const timer = setTimeout(() => controller.abort(), milliseconds);
    try {
      const response = await fetch(path, {...options, method:'POST', signal:controller.signal});
      if (!response.ok) throw Error('Local audio processing failed');
      return await response[read]();
    } finally {
      clearTimeout(timer);
      if (this.request === controller) this.request = null;
    }
  }
  async prepareExpression(blob, url) {
    if (!this.context?.decodeAudioData) return;
    try {
      const buffer = await this.context.decodeAudioData(await blob.arrayBuffer());
      if (this.audioUrl === url) this.levels = playbackEnvelope(buffer);
    } catch {
      // Some devices can play a file even when Web Audio cannot decode it.
    }
  }
  speechLevel() {
    if (this.stage !== 'speaking' || this.audio.paused || this.audio.ended) return 0;
    const t = this.audio.currentTime || 0;
    if (!this.levels) return .34 + .23 * Math.sin(t * 24);
    return this.levels[Math.floor(t * 40)] || 0;
  }
  async speak(text, epoch) {
    if (!this.current(epoch)) return;
    this.stage = 'preparing'; this.update('Preparing the interviewer voice...');
    this.stream.getAudioTracks().forEach(t => t.enabled = false);
    try {
      const prepare = this.ui('voice-mode').value === 'quick' ? this.getSession().id : undefined;
      const blob = await this.audioRequest('/api/voice/speak', {
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify({text,prepare})
      }, 'blob', 30000);
      if (!this.current(epoch)) return;
      this.releaseAudio(); this.audioUrl = URL.createObjectURL(blob); this.audio.src = this.audioUrl;
      this.prepareExpression(blob, this.audioUrl);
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
        this.ui('voice-timing').textContent = 'Last response started ' + elapsed.toFixed(1) + ' s after your last words.';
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
    if (!this.current(epoch) || this.turn) return;
    const turn = this.turn = {
      epoch, started:performance.now(), gate:new SpeechGate(), parts:[], bytes:0,
      waiting:false, clipped:false, graceUntil:0, promptAt:20000, prompted:false
    };
    try {
      this.stream.getAudioTracks().forEach(t => t.enabled = true);
      turn.mime = ['audio/webm;codecs=opus','audio/ogg;codecs=opus','audio/mp4'].find(t => MediaRecorder.isTypeSupported(t));
      this.recordSegment(turn);
      this.stage = 'listening';
      this.showDraft(turn);
      this.update('Listening. Pause to send automatically or choose Next when done.');
      const samples = new Float32Array(this.analyser.fftSize);
      this.timer = setInterval(() => {
        if (this.turn !== turn || !this.current(epoch)) return;
        this.analyser.getFloatTimeDomainData(samples);
        const rms = Math.sqrt(samples.reduce((sum,v) => sum + v*v, 0) / samples.length);
        this.ui('mic-level').value = Math.min(1, Math.sqrt(rms*5));
        this.detect(turn, rms, performance.now());
      }, 100);
    } catch (error) { this.stop('Recording failed. Check the microphone and start voice again.'); }
  }
  recordSegment(turn) {
    const recorder = this.recorder = new MediaRecorder(this.stream, turn.mime ? {mimeType:turn.mime} : undefined);
    const chunks = [];
    recorder.ondataavailable = e => {
      if (this.turn !== turn || !e.data.size) return;
      turn.bytes += e.data.size;
      if (turn.bytes > 20*1024*1024) {
        this.stop('Recording exceeded 20 MB. Please try a shorter answer.');
        return;
      }
      chunks.push(e.data);
    };
    recorder.onerror = () => {
      if (this.turn === turn) this.stop('Microphone recording failed. Start voice again to retry.');
    };
    recorder.onstop = () => {
      if (this.turn !== turn) return;
      if (recorder === this.recorder || !chunks.length) {
        this.recoverTurn(turn, 'Recording stopped early. Record again or type your answer.');
        return;
      }
      const blob = new Blob(chunks, {type:recorder.mimeType});
      if (turn.closing === recorder) {
        turn.closing = null;
        if (turn.waiting) {
          turn.lastSegment = blob;
          return;
        }
      }
      this.recognize(turn, blob);
    };
    recorder.start(250);
    this.startPreview(turn);
  }
  showDraft(turn) {
    const box = this.ui('live-transcript');
    const text = [...turn.parts.map(part => part.text.trim()), turn.draft].filter(Boolean).join(' ');
    box.textContent = text || (turn.waiting ? 'Transcribing your answer…' : 'Your words will appear here as you speak.');
    box.scrollTop = box.scrollHeight;
  }
  // Short, complete preview files leave the original recording intact. Only
  // the original goes into turn.parts, command recognition or submission.
  startPreview(turn) {
    const preview = this.preview = {chunks:[], bytes:0};
    try {
      const recorder = preview.recorder = new MediaRecorder(this.stream, turn.mime ? {mimeType:turn.mime} : undefined);
      recorder.ondataavailable = e => {
        if (preview !== this.preview || !e.data.size) return;
        preview.bytes += e.data.size;
        if (preview.bytes > 20*1024*1024) { this.stopPreview(); return; }
        preview.chunks.push(e.data);
      };
      recorder.onerror = () => { if (preview === this.preview) this.stopPreview(); };
      recorder.onstop = async () => {
        if (preview !== this.preview || !preview.send || !preview.chunks.length) return;
        const blob = new Blob(preview.chunks, {type:recorder.mimeType});
        this.startPreview(turn);
        const next = this.preview;
        if (!next) return;
        const controller = next.controller = new AbortController();
        try {
          const result = await this.audioRequest('/api/voice/transcribe', {
            headers:{'Content-Type':blob.type || 'application/octet-stream', 'X-Cadence-Preview':'1'}, body:blob
          }, 'json', 8000, controller);
          if (this.preview !== next || this.turn !== turn || result.retry || !result.text?.trim()) return;
          turn.draft = [turn.draft, result.text.trim()].filter(Boolean).join(' ');
          this.showDraft(turn);
        } catch {
          // Preview is optional. The full recording is still being captured.
        } finally { next.controller = null; }
      };
      recorder.start(250);
    } catch { this.stopPreview(); }
  }
  stopPreview() {
    const preview = this.preview;
    this.preview = null;
    preview?.controller?.abort();
    if (preview?.recorder?.state === 'recording') preview.recorder.stop();
  }
  previewSpeech(turn, now) {
    const preview = this.preview;
    if (!preview || preview.send || turn.waiting) return;
    preview.since ??= now;
    if (now-preview.since < 3000 || preview.controller) return;
    preview.send = true;
    try { preview.recorder.stop(); } catch { this.stopPreview(); }
  }
  canFinish() {
    const turn = this.turn;
    return !!(this.active && this.stage === 'listening' && turn &&
      (turn.gate.heard || turn.waiting || turn.parts.length));
  }
  finishAnswer() {
    if (!this.canFinish()) return;
    this.finishCapture(this.turn, 'Finishing your answer…');
  }
  finishCapture(turn, message) {
    clearInterval(this.timer);
    this.stage = 'transcribing';
    this.ui('mic-level').value = 0;
    this.stream.getAudioTracks().forEach(t => t.enabled = false);
    this.update(message);
    if (turn.gate.heard) this.closeSegment(turn, false);
    else {
      this.discardRecorder();
      if (!turn.waiting) this.drainCapture(turn);
    }
  }
  detect(turn, rms, now) {
    const gate = turn.gate;
    const gap = gate.sample(rms, now);
    this.ui('voice-next').disabled = !this.canFinish();
    if (gate.heard) turn.graceUntil = 0;
    if (gap >= 500 && gap < 5000) {
      this.pausePattern = Math.min(3500, Math.max(this.pausePattern || 0, gap+450));
    }
    const elapsed = now-turn.started;
    const quiet = now-gate.lastSpeech;
    const relaxed = this.ui('voice-pause').value === 'relaxed';
    const patience = Math.max(relaxed ? 3500 : 1750, this.pausePattern || 0);
    const status = this.ui('voice-status');
    if (elapsed >= 119000) {
      if (turn.waiting || gate.heard || turn.parts.length) {
        // Never submit a possibly cut-off sentence at the recording limit.
        turn.clipped = (gate.heard && quiet < patience) || now-gate.lastHit < 250;
        this.finishCapture(turn, 'Answer time reached. Checking the recording…');
      } else this.stop('No answer recorded. Start voice when you’re ready.');
      return;
    }
    if (gate.heard) {
      // Continue capturing while recognition runs. A second utterance belongs
      // to this answer, even if the first transcript arrives in the meantime.
      if (!turn.waiting && quiet >= (relaxed ? 1800 : 1050)) {
        this.closeSegment(turn, true);
      } else if (quiet < 450) {
        this.previewSpeech(turn, now);
        status.textContent = elapsed >= 105000 ? 'Please wrap up your answer soon.' : 'Listening…';
      } else status.textContent = 'Still listening. Take a moment if you need it.';
      return;
    }
    if (turn.waiting) {
      status.textContent = 'Transcribing… Keep speaking or choose Next to finish.';
      return;
    }
    // Give a first new syllable a second sample before committing the turn.
    if (now-gate.lastHit < 150) return;
    if (turn.parts.length) {
      const last = turn.parts.at(-1);
      const delay = soundsUnfinished(last.text) ? Math.max(4500, patience) : patience;
      if (quiet >= delay && now >= turn.graceUntil) this.completeTurn(turn);
      else status.textContent = 'Still listening. You can continue.';
      return;
    }
    if (elapsed >= turn.promptAt && !turn.prompted) {
      turn.prompted = true;
      status.textContent = 'Take your time. Start speaking when you’re ready.';
    }
    if (elapsed >= turn.promptAt + 15000) this.stop('No speech detected. Start voice when you’re ready.');
  }
  closeSegment(turn, keepListening) {
    const previous = this.recorder;
    this.stopPreview();
    // On Next or at the limit, close even when the previous transcription
    // is pending. Process these two recordings in their original order.
    if (!keepListening && turn.waiting) turn.closing = previous;
    turn.waiting = true;
    this.showDraft(turn);
    turn.gate.heard = false;
    turn.gate.hits = 0;
    try {
      // Install the continuation recorder first. Each recorder produces its
      // own complete file, including a container header and final data event.
      if (keepListening) this.recordSegment(turn);
      else this.recorder = null;
      previous.stop();
    } catch {
      this.recoverTurn(turn,'The microphone stopped. Record again or type your answer.');
    }
  }
  drainCapture(turn) {
    if (turn.lastSegment) {
      const blob = turn.lastSegment;
      turn.lastSegment = null;
      this.recognize(turn, blob);
    } else if (!turn.closing && turn.parts.length) this.completeTurn(turn);
    else if (!turn.closing) this.stop('No answer recorded. Start voice when you’re ready.');
  }
  async recognize(turn, blob) {
    try {
      const result = await this.audioRequest('/api/voice/transcribe', {
        headers: {'Content-Type':blob.type || 'application/octet-stream'}, body:blob
      }, 'json', 90000);
      if (this.turn !== turn || !this.current(turn.epoch)) return;
      if (typeof result.text !== 'string' || typeof result.retry !== 'boolean' ||
          (!result.retry && !result.text.trim())) throw Error('Invalid transcript');
      turn.waiting = false;
      turn.draft = '';
      if (!result.retry && thinkingRequest(result.text)) {
        const now = performance.now();
        turn.graceUntil = turn.gate.heard ? 0 : now + 10000;
        turn.promptAt = now-turn.started+20000;
        this.update('Take your time. I’m listening.');
      } else {
        turn.graceUntil = 0;
        turn.parts.push(result);
      }
      this.showDraft(turn);
      if (this.stage === 'transcribing') this.drainCapture(turn);
    } catch {
      if (this.turn === turn) this.recoverTurn(turn,'Transcription failed. Check the answer or record it again.');
    }
  }
  discardRecorder() {
    this.stopPreview();
    const recorder = this.recorder;
    this.recorder = null;
    if (recorder?.state === 'recording') {
      recorder.onstop = null;
      recorder.stop();
    }
  }
  endCapture() {
    this.turn = null;
    clearInterval(this.timer);
    this.ui('mic-level').value = 0;
    this.stream?.getAudioTracks().forEach(t => t.enabled = false);
    this.discardRecorder();
  }
  recoverTurn(turn, message) {
    this.endCapture();
    this.request?.abort();
    this.onTranscript(turn.parts.map(part => part.text.trim()).join(' '));
    this.review(message);
  }
  completeTurn(turn) {
    const result = {
      text:turn.parts.map(part => part.text.trim()).filter(Boolean).join(' '),
      retry:turn.parts.some(part => part.retry),
      message:turn.parts.find(part => part.retry)?.message
    };
    this.endCapture();
    if (turn.clipped || (turn.parts.length > 1 && result.retry)) {
      this.onTranscript(result.text);
      this.review('Part of your answer may be missing. Check the transcript or record again.');
      return;
    }
    this.finishedAt = turn.gate.lastSpeech;
    this.acceptTranscript(result, turn.epoch);
  }
  async acceptTranscript(result, epoch) {
    try {
      // Treat only a standalone request as a command, never a phrase in an answer.
      const command = result.text.trim().replace(/[.,!?]/g,'').replace(/\s+/g,' ');
      if (!result.retry && /^(?:please )?(?:stop voice|turn off (?:the |my )?microphone)(?: please)?$/i.test(command)) {
        this.onTranscript('');
        this.stop('Microphone off. Your place is saved.');
        return;
      }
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
  releaseAudio() {
    this.levels = null;
    this.audio.onended = null; this.audio.onerror = null; this.audio.pause();
    this.audio.removeAttribute('src');
    if (this.audioUrl) URL.revokeObjectURL(this.audioUrl);
    this.audioUrl = null;
  }
  stop(message) {
    this.finishedAt = null;
    this.active = false; this.epoch++; this.stage = 'idle';
    this.endCapture(); this.request?.abort(); this.releaseAudio();
    this.stream?.getTracks().forEach(t => { t.onended = null; t.stop(); }); this.stream = null;
    this.source?.disconnect();
    if (this.context && this.context.state !== 'closed') this.context.close().catch(() => {});
    this.update(message);
  }
}
