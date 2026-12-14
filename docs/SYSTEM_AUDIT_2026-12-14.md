# Interviewer system audit — 14 December 2026

Verdict: functional local prototype; not ready for unattended candidate interviews.

Scope: current source review; 39 Python tests and 7 simulated frontend tests rerun successfully; isolated temporary-store failure/retry probes; a simulated microphone timing probe; inspection of the completed eight-turn Agent-K evidence in reports/agent_k_demo/state.json. No application code or real candidate sessions changed. Earlier synthetic audio measurements were inspected, not rerun as a fresh benchmark. Real microphone, speakers, room noise, browser interaction and Teams were not tested in this audit.

## High priority

### H1 — Repeated questions consume interview turns (observed demo)

Question 4 exactly repeated question 3; question 6 exactly repeated question 5. The candidate had already answered or explained the missing documentation. Reproduce by reviewing those pairs in the Agent-K replay. There is no duplicate check in backend/grounding.py:55; backend/live_interviewer.py:186 accepts the generated question and increments the count. Add normalized duplicate detection and a bounded regeneration/fallback policy. Verify that retries do not consume turns.

### H2 — Response delays break conversational use (observed demo)

Five model-generated replies took 99.97, 94.67, 88.57, 208.55 and 90.58 seconds from submitted answer audio to next audio ready. Median: 94.67 seconds. Standard HR/closing replies took 5.43–8.16 seconds. These measurements exclude the candidate speaking and the browser silence timer. Optimize and benchmark recognition, prompt processing, generation and synthesis separately. A faster replacement model must also pass question-quality checks.

### H3 — Incorrect speech transcripts are accepted automatically (observed demo)

The round trip changed 14.2% to “14, 2%”, ARIMA to “Arama”, and added trailing // to the first answer.0 Word similarity reported 1.0 on the first turn because punctuation is ignored, so that metric is not proof of numeric accuracy. Test financial numbers and acronyms explicitly; flag uncertain material terms for spoken confirmation or correction.

### H4 — Valid source IDs do not validate factual claims (reproduced validator probe)

With only the source “Build Python APIs.”, validate_question accepted “How did you save your previous employer ten million dollars?” when given source_ids=["JD-1"]. This is a deterministic validator test, not evidence that the live model generated that sentence. backend/grounding.py:55 checks shape, IDs and labels, not whether a claim follows from the source. Add claim/evidence verification or use constrained, non-presupposing question construction. Do not describe ID validation as hallucination prevention.

### H5 — Retrying an answer can advance the interview twice (reproduced temporary-store probe)

Submitting the same answer twice through answer_events consumed two questions. The request contains no expected question ID, session version or idempotency token. A delayed retry or stale second tab can attach the answer to the next question. The global generation lock only prevents overlapping processing, not sequential duplicate requests. Add a turn ID and an idempotency key; replaying a request must return its original result without another mutation. Reference: backend/live_interviewer.py:174 and frontend/interviewer.js:28.

### H6 — Model failure leaves the candidate answer unsaved (reproduced temporary-store probe)

Injected a grounded-provider failure after submitting an answer: the stored session contained no copy of that answer. Persistence happens only after successful generation at backend/live_interviewer.py:219. The UI retains text in memory, but reloading loses that draft. Store an answer with a pending-response state before generation, and retry generation separately without resubmitting or duplicating the candidate answer.

## Medium priority

### M1 — Follow-up controller exists but is not connected (source review + observed coverage)

backend/interview_controller.py provides bounded next/follow-up/clarification selection, but the live request path does not call it. Categories come from the fixed question plan; prompts request adaptation without a validated decision step. The demo carried all four category labels yet remained heavily focused on forecasting/working capital, with little substantive SQL or stakeholder exploration. Integrate and validate the controller, track competencies actually explored, and reserve turns for untested JD requirements. Existing controller unit tests do not demonstrate live integration.

### M2 — Brief noise can defeat the no-speech timeout (reproduced simulated-device probe)

Supply two above-threshold 100 ms samples, then silence. At 21 seconds the recorder remains active. frontend/voice.js:102 increments speechFrames, but the 20-second no-speech timeout requires exactly zero frames and automatic submission requires at least five. One to four noise samples can leave recording running until the approximately 119-second cap. Use a sustained-speech detector plus an independent inactivity timeout; test clicks, coughs and short utterances.

### M3 — Opening saved interviews leaves misleading setup fields (source review)

frontend/interviewer.js:57 loads the conversation, but render() does not populate the left-side role, resume, JD or other configuration. Reproduction to verify in the browser: create interview A, enter different setup B, then open saved A; its conversation loads while B remains in the setup form. Clearly separate “new interview setup” from the selected interview, or populate read-only saved configuration. Browser reproduction remains unperformed.

### M4 — Older sessions disappear from the selector (source review)

Store.list() uses LIMIT 50 without pagination at backend/live_interviewer.py:62. After 51 sessions the oldest session is still in the database but cannot be found through the saved-interview dropdown. Add pagination/search and distinguish archived sessions from deleted ones.

## Deployment and acceptance gaps, not newly discovered local-mode bugs

- No user authentication or per-candidate access isolation. The current localhost binding is appropriate for a single-user prototype; it is not a company deployment design. Session APIs include resume/JD text. Add access control before exposing them beyond this use case.
- One global question-generation lock rejects another interview's answer with HTTP 409; speech requests share a lock as well. Concurrent interviews need explicit capacity management and queues.
- No session delete/retention UI or API. Resumes and transcripts persist in the SQLite database. Add a deliberate retention and deletion workflow before real candidate operation.
- Browser voice is turn-based. Speaking over the interviewer does not interrupt it automatically; the microphone is disabled during playback. The existing button interruption is a separate capability. Teams is not integrated.
- Scanned PDFs, legacy .doc, non-English speech and long document limits are documented limitations, not regressions found here.

## What passed and what the passes mean

All 46 existing tests passed. They cover document extraction and validation, interview mechanics, speech boundaries and simulated voice lifecycle behavior. The earlier real synthetic-audio demo completed all eight turns. These passes do not establish semantic interview quality, human microphone performance, concurrency readiness or absence of hallucinations.

Recommended order: repair retry/persistence correctness and question repetition; add material transcript confirmation; connect the tested follow-up controller; reduce and remeasure latency; then perform real browser/microphone tests before company or Teams deployment.
