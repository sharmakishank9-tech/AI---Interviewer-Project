# Active development objective

Build and validate a free-first voice interviewer using open-source software and
permissively licensed model weights. Accept resume, role and JD; ask grounded
technical, behavioral, scenario and HR questions; assess answer content; choose
clarification, a bounded follow-up, or the next competency. Add local speech
recognition, synthesis, end-of-turn detection, interruption handling and review
records. Then demonstrate a clearly identified Teams participant with bidirectional
audio in an authorized test meeting. Preserve existing project data.

No paid inference services, trial-credit dependency, account purchases, hidden
recording or automatic hiring decisions. Existing video training remains a separate,
limited experiment; it is not the voice engine and requires no new training now.

## Persistent work-loop prompt

Read this objective and inspect the current source, tests, artifacts and live
process handles. Treat the worktree as authoritative. Work on the highest-impact
unmet requirement; do not substitute more text-only features for voice or Teams.

1. Identify a measurable gap and its current evidence.
2. Choose one bounded implementation or experiment that can close it.
3. Make the change while preserving source recordings, models and saved sessions.
4. Run relevant unit tests and at least one real integration check for changes to
   model, audio or meeting behavior. Mocks alone do not prove those capabilities.
5. Inspect actual transcripts, generated questions and latency. Fix failures;
   do not relabel poor outputs as successes or infer correctness from source IDs.
6. Record the result, limitations and next action. Continue independent work when
   an external dependency is unavailable. Poll existing live jobs rather than
   restarting them because observation timed out.
7. Ask only for genuinely missing access or decisions, such as an authorized
   Teams test meeting. Never bypass meeting admission or tenant policy.
8. Audit every acceptance requirement before reporting completion. If blocked,
   state the exact missing dependency, preserving all completed work.

This file is a work instruction, not an installed background scheduler. The goal
manager currently retains the older blocked goal and rejected its replacement;
this document does not claim that managed goal state changed.

## Acceptance gates

- Source-linked questions and reviewable answer evidence across representative
  technical and nontechnical roles; no blanket claim of universal role accuracy.
- Controller distinguishes sufficiently answered, missing-detail, uncertain-audio
  and no-experience cases; maximum two consecutive probes per competency and a
  finite question budget. Unclear audio is not treated as poor job performance.
- Real microphone audio reaches local STT and generated question audio is played
  in the browser; no paid API in this path.
- Pauses, interruption, silence, echo and disconnection have explicit tests.
- Report STT, decision/model, TTS and end-to-end latency separately. Target median
  answer-end to first audible response <=3 seconds; report actual p50/p95 and
  hardware. Do not claim this target before measuring it.
- Human-reviewed mock interviews check repeated questions, relevance, unsupported
  claims and follow-up decisions, not only response shape.
- A disclosed Teams test participant joins an authorized meeting, receives the
  candidate's speech, speaks questions, handles interruptions and leaves cleanly.
- Candidate/organizer notice, local retention controls and human review are part
  of the test flow. No inference of personality, emotion or honesty from voice.

## Initial dependency observations

Local Kokoro, faster-whisper and ONNX Runtime are installed in `.app-venv`.
Kokoro and Whisper base.en models are downloaded under `voice/models`.
The browser voice loop and same-origin speech endpoints are implemented.
Synthetic speech passed the HTTP recognition -> interview -> speech check;
two measured responses took 50.58 and 62.21 seconds. The latest run spent 54.10 seconds in interview generation. Browser-style WebM/Opus transcription also passed a real local endpoint check.
Seven simulated frontend lifecycle tests pass, but browser access was unavailable,
so human microphone/playback, room echo, noise and automatic interruption remain unverified.
The separate answer assessment controller is still not integrated into live turns;
current questions use the grounded prompt and planned categories, not a validated
follow-up decision system. Pipecat is not installed. Ollama has phi3:mini and mistral locally.
Docker CLI exists but its engine is unavailable. No authorized Teams test meeting
has been supplied. These are observations, not proof that local voice is blocked.

## Delivery sequence

1. Evidence-based answer controller and regression examples.
2. Local STT/TTS smoke test and browser voice integration.
3. Turn-taking, interruption and latency optimization; benchmark smaller models.
4. Teams bridge proof of concept after local voice passes its tests.
