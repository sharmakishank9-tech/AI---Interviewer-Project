# Cadence AI Interviewer product and engineering report

**17 December 2026 · Internal pilot · Product and engineering**

Cadence can run an English mock interview from a résumé and a job description, ask follow-up questions by voice or text, and give a trainer a record to review. The next step is a supervised internal pilot.

### What the team can use today

A candidate can upload documents, correct the extracted text and complete an interview without pressing a button between ordinary spoken answers. A trainer can inspect the questions, original answers, source excerpts and details that need clarification.

| Decision area | Current position |
| --- | --- |
| Default experience | Use Quick guided questions for live practice. This mode chooses prompts locally and has the strongest test coverage. |
| Model generation | Optional local generation can take too long. Cadence falls back to guided questions when the model stalls or fails validation. |
| Human review | A trainer checks the evidence and interprets the answers. Cadence gives no competency score or hiring recommendation. |
| Release scope | Use synthetic materials for remote trials. Individual accounts, data retention controls and real microphone evaluation remain open. |

### Evidence for that recommendation

The current build passed 77 backend tests and 34 simulated frontend tests. Across 104 synthetic roles, every guided interview mentioned its expected job phrase. That result supports role-specific wording. It leaves interview depth and performance on unfamiliar real records unmeasured.

### How to use this report

Pages 2 and 3 explain progress and the candidate experience. Pages 4 and 5 describe the architecture and hands-free workflow. Pages 6 and 7 cover evidence and data handling. Pages 8 and 9 give the operating instructions and proposed pilot plan.

_Snapshot taken 17 December 2026. The report includes local changes beyond Git revision ca0e642. Deployment credentials, candidate records and temporary tester links are excluded._

## What the team has built

The project began with analysis of recorded interviews. Its main product today is a live browser interviewer. The original video analyzer and the training experiment are separate parts of the repository.

| Milestone | What changed | Result for a tester |
| --- | --- | --- |
| Recorded interviews | The legacy service extracts audio, transcribes recordings and identifies questions. | A recording can be analyzed separately from a live session. |
| Training experiment | A small language model learned from seven verified on-screen questions. | The experiment did not establish useful follow-up behavior. |
| Reliable interviews | The server saves an answer before generation and checks each retry. | A refreshed tab can recover a pending answer. |
| Role coverage | The app extracts duties and skills, records topics already discussed and flags possible conflicts. | A conservator and a data engineer now receive different interview plans. |
| Hands-free voice | The browser keeps listening during recognition and joins continued speech. | An ordinary answer advances without a manual submit step. |

### What the recordings established

The recording audit identified two audible videos and one silent video. The dialogue review contained 90 segments with unverified speaker labels. That prevents a reliable pairing of candidate answers with interviewer follow-ups.

A separate LoRA experiment adapted SmolLM2-135M-Instruct for three epochs and 21 optimizer steps. Training loss fell from 1.7039 to 1.4687. Two unscored probes from a held-out recording continued the transcript instead of producing useful follow-ups.

**Training decision**   Keep the adapter experimental. Before another run, verify speakers and permission to use the material, label real question and answer pairs, and reserve complete conversations for evaluation.

_Evidence in the repository includes docs/GOAL_AUDIT.md, training/README.md and docs/SPRINT_1_RELIABLE_TURNS.md. Earlier audit totals describe earlier builds._

## How an interview works

The role defines the purpose of the interview. The job description supplies requirements, the résumé supplies claims, and the candidate’s own answers guide follow-up questions.

**1   Prepare**   Choose a role and optional experience level. Upload or paste the résumé and job description. Review the text, especially dates, technical names and columns. Choose 4 to 20 questions and select Voice or Text.

**2   Conduct**   Cadence starts with a professional skill, then covers behavioral examples, hypothetical scenarios and HR topics. In an eight-question plan each category receives two slots. A follow-up uses one of those slots.

**3   Adapt**   The interviewer tracks terms already asked about and details the candidate has provided. It can ask who did the work, how it was checked or what happened next. It avoids consecutive probes about the same example.

**4   Review**   Open Interview review after completion. Check excerpts, topic references and possible discrepancies against the answers. The trainer can export a JSON record and choose a practice prompt for the next session.

### Example from a synthetic museum interview

> **Résumé** “I led the restoration of the North Wing frescoes.”

> **Candidate** “I only observed that restoration.”

> **Cadence** “To help me understand how this example relates to your resume, which responsibilities, if any, did you handle yourself?”

> **Candidate** “I recorded the dates.”

> **Next scenario** “Suppose you need to plan reversible treatments with incomplete information. What would you check first?”

### How the trainer should interpret it

The review keeps both statements and the clarification. They may describe different tasks or stages of a project. A trainer should confirm that context before drawing a conclusion. A topic mention alone does not demonstrate skill.

_If there is no suitable question slot left, the discrepancy stays in the review for human follow-up._

## System architecture

The browser handles the interview interface and microphone. A Python service on the host coordinates document extraction, question selection, optional local inference, speech processing and SQLite storage.

| Layer | Technology | Responsibility |
| --- | --- | --- |
| Browser | HTML, CSS, JavaScript, Web Audio and MediaRecorder | Displays questions, estimates speech activity, records audio and plays replies. |
| Application | Python ThreadingHTTPServer | Serves the interface and JSON endpoints. Streams answer status as newline-delimited JSON. |
| Documents | pypdf, ZIP and XML readers, UTF-8 | Extracts text from PDF, DOCX and TXT files for review. |
| Interview logic | Python rules, prompt bank and document excerpts | Builds the role plan, chooses a topic and checks for repetition or a missing detail. |
| Language model | Ollama with Phi-3 Mini or Mistral | Optionally generates a question as structured JSON. Guided mode can run without model inference. |
| Speech | faster-whisper base.en, Silero VAD and Kokoro ONNX | Recognizes English speech on CPU and generates the next spoken question. |
| Persistence | SQLite and versioned session JSON | Keeps the reviewed documents, conversation, pending turn, request receipts and review evidence. |

### How the server protects a turn

The client sends the answer with a request ID, turn number and session version. The server saves a pending turn and acknowledges it. It prepares the next question, checks for repetition, then saves the completed turn before releasing the result.

A matching retry returns the current session. The server rejects conflicting edits from an older tab. A per-session lock and conditional database update protect the interview while another session continues.

_The live entry point is backend/live_interviewer.py. The separate FastAPI application in backend/main.py belongs to the recorded-video analyzer. The two workflows have different storage behavior._

## How Cadence listens and responds

After asking a question, Cadence turns on the microphone. It estimates the room noise level, listens for speech and starts transcribing during a likely pause. If the candidate resumes, the browser keeps both parts in the same answer.

| Trigger | Default behavior |
| --- | --- |
| About 1.1 seconds of quiet | Recognition can begin on a complete recording while the next segment is captured. |
| About 1.75 seconds of quiet | Earliest ordinary submission once recognition has finished. Longer observed pauses can raise the minimum to 3.5 seconds. |
| Unfinished phrase | An ending such as “because” allows at least 4.5 seconds. Extra thinking time starts at 3.5 seconds for ordinary answers. |
| No reply | After about 35 seconds without an answer, the microphone turns off and the current question stays available. |
| Recording limit | A turn has a 20 MB budget and a cutoff near two minutes. Speech that appears cut off goes to correction. |
| Unclear recognition | One unclear recording prompts a spoken retry. Repeated uncertainty or a partial combined answer goes to review. |

### Useful spoken requests

**“Give me a moment”**   A standalone request buys thinking time without using a question. “Let me think” works the same way.

**“Please repeat the question”**   Cadence can replay the question twice. A third request opens the correction controls.

**“Stop voice”**   The spoken command takes effect after recognition. Use Stop voice in the footer for immediate microphone release.

### Where speech can still go wrong

The microphone is muted during playback. Wait for Listening before replying. Background speech, long pauses, names and figures remain difficult. Headphones and optional transcript review help during a pilot.

_These timing values are configured thresholds. Actual playback also depends on recognition, question selection, synthesis and the network. See docs/HANDS_FREE_VOICE.md for the test method._

## What the tests establish

The 17 December rerun confirms that the automated checks pass in this workspace. The strongest evidence concerns session handling and guided question coverage. Real conversation quality still needs a human trial.

| Check | Result | What was measured |
| --- | --- | --- |
| Python suite | 77 passed | Backend logic, imports, saved turns, review, access boundaries and speech handling. |
| Browser logic | 34 passed | Simulated microphone activity, pauses, delayed recognition, recovery and consecutive turns. |
| Guided roles | 104 of 104 | Across 13 industries, each eight-question script was distinct and included its expected job phrase. |
| Question checks | 832 of 832 | Every question carried a job description excerpt. The check found no repeats within an interview. |
| Term coverage | 220 of 220 | Every extracted term appeared in the questions. A mention alone says little about the depth of the probe. |

### What the benchmark leaves open

The team used these cases during development. Each short English job description came with the same résumé, “Assisted in relevant projects.” Every answer was “I observed the process.” The benchmark bypasses microphones and Ollama. A fresh set of roles and varied answers is needed to judge generalization.

### Why the timing results differ

**14 December audit**   For five model-generated replies, the median time from submitted audio to the next audio being ready was 94.67 seconds, excluding the silence timer. Recognition changed “14.2%” and “ARIMA” in that test.

**17 December voice check**   Five synthetic Kokoro clips took 1.72 to 3.90 seconds each for recognition alone. The check simulated microphone levels. The two runs measured different parts of the conversation.

The current live model path uses a six-second socket timeout and suspends model attempts for 90 seconds after a timeout or connection failure. Guided prompts keep the interview moving. We still need a current end-to-end median and a measure of slow turns.

_Recorded checks are in docs/SYSTEM_AUDIT_2026-12-14.md and docs/HANDS_FREE_VOICE.md. The guided benchmark design and its limits are documented in docs/GENERALIZATION.md._

## How to protect interview records

For the first shared pilot, use fictional résumés and job descriptions. Explain where speech and text go, get the participant’s agreement and assign one person to verify cleanup after each session.

| Information | What happens in the live app |
| --- | --- |
| Uploaded documents | The host extracts the text in memory. The reviewed text is saved with the interview. Original upload files are discarded. |
| Voice and playback | The host transcribes live answer audio in memory. The transcript is saved. An in-memory cache can retain synthesized speech after an interview is deleted. |
| Local interview history | The default SQLite file is database/live_interviews.db. Sessions include documents, questions, answers, evidence and recovery information. |
| Copies outside the session | Downloaded JSON, backups, open tabs and recordings from the separate video analyzer must be handled separately. |

### Choose the right access mode

**Local use**   The standard server listens on 127.0.0.1. Anyone who can reach that local app can read its history. Keep it on a trusted machine. The local path can operate without paid inference APIs. Hardware, setup and hosting still have costs.

**Remote tester**   The tester server uses a separate database, a temporary login and a browser cookie. Speech and documents cross the HTTPS tunnel provider on their way to the host. People sharing one browser profile can see the same history.

### Close out the pilot

Stop voice, open History, select the intended record, choose Delete selected interview and confirm. If processing is underway or the version has changed, reopen History and check again. Verify that the intended record is gone.

Delete pilot records before rotating access. A new login, cleared cookies or a different browser can hide older records while leaving the data on disk. There is no automatic expiry for stored interviews.

_Before broader access, add individual accounts, administrative cleanup and a retention policy. No live web verification or Microsoft Teams meeting integration is connected._

## Run and verify the local app

Use PowerShell from the project root on Windows. Python runs the application. Node.js runs the frontend tests. The speech packages and model downloads are required for voice interviews.

### Set up a fresh environment once

~~~powershell
python -m venv .app-venv
$python = ".\.app-venv\Scripts\python.exe"
& $python -m pip install -r backend/requirements-live.txt
& $python -m pip install -r voice/requirements.txt
& $python -m voice.setup_models
& $python -m voice.setup_stt
~~~

### Start a practice interview

~~~powershell
.\start.bat
~~~

Open http://127.0.0.1:8001 and choose Quick guided questions. For optional model generation, start Ollama with the selected model installed, such as phi3:mini or mistral:latest. Stop the host with Ctrl+C.

| If this happens | What to check |
| --- | --- |
| Import fails | Use PDF, DOCX or UTF-8 TXT up to 10 MB per file. PDFs allow 50 pages. Unlock protected files and run OCR on scans first. |
| Setup will not start | Review and save both documents. Each accepts up to 10,000 characters. Enter a role. |
| Voice is unavailable | Check microphone permission and the selected input. Verify GET /api/voice/status and restart after model setup. Use Text if needed. |
| A turn was interrupted | Reopen the interview from History. Retry a pending saved answer once. If the next question is visible, continue from there. |

### Reproduce the automated checks

~~~powershell
.\.app-venv\Scripts\python.exe -m unittest discover -s tests -q
node --test tests/voice_frontend.test.cjs
.\.app-venv\Scripts\python.exe -m scripts.benchmark_generalization
~~~

_For a smoke test, use a four-question fictional profile. Check playback, a mid-answer pause, a repeat request, one saved answer per turn, review and deletion. The README contains additional setup and recovery details._

## How to decide whether to expand

Start with 10 to 20 supervised practice interviews using fictional profiles and consenting volunteers. Keep Quick guided questions as the baseline. The following pilot plan is a recommendation for the team.

| Priority and owner | Work to do | Evidence for the decision |
| --- | --- | --- |
| 1   Voice testing · QA lead | Vary laptops, microphones, accents and room noise. Try long pauses, short answers, numbers and acronyms. | Count early cutoffs, missed words, transcript corrections and duplicate submissions per turn. |
| 2   Turn speed · Engineering | Time the last spoken word through the next audible question. Separate silence, recognition, question selection, synthesis and playback. | Report median and 95th percentile by mode and device. Record timeouts and fallbacks separately. |
| 3   Interview depth · Trainer | Use unfamiliar roles and varied answers. Compare guided and generated questions on the same examples. | Review relevance, unsupported assumptions, missed follow-ups and repeated topics. Save examples of errors. |
| 4   Access controls · Product and IT | Check separate tester profiles, interrupted requests and deletion. Define access and retention rules. | Stop the pilot if records cross users or one answer advances twice. Fix the cause and retest before resuming. |

### Decision after the pilot

Review failed turns with a trainer and agree on acceptable delay and correction rates before expanding. Prioritize the largest measured problem. If transcription loses figures, test confirmation of key terms before changing the question model.

Later work can include a trainer-approved rubric with exact answer excerpts and an “insufficient evidence” option. Evaluate Teams integration only after the browser pilot meets the agreed targets and user access controls are in place.

### Where engineers should start

Trace a spoken turn through frontend/voice.js and frontend/interviewer.js, then backend/live_interviewer.py. Check role_plan.py, quick_questions.py and interview_memory.py for selection, reliable_turns.py for retries and interview_review.py for evidence. These Python modules are in backend/.

_Keep a dated pilot log with the build revision, mode, device, sample size and observed failures. Exclude identifying transcripts from general progress reports._
