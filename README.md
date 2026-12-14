# Company AI Interviewer

Local interviews grounded in a candidate resume, job role, job description, and live answers.

## Start

First install the local app dependencies:

```powershell
python -m venv .app-venv
.\.app-venv\Scripts\python.exe -m pip install -r backend/requirements-live.txt
```

Run Ollama with `phi3:mini` installed, then double-click `start.bat` or run `.\.app-venv\Scripts\python.exe -m backend.live_interviewer`.

Open http://127.0.0.1:8001. Upload the resume and JD as PDF, Word (`.docx`), or UTF-8 text (`.txt`), or paste their text. Review and edit the extracted text, choose the role and 4–20 questions, and start. Each upload is limited to 10 MB; PDFs may contain at most 50 pages. Resume text is limited to 8,000 characters and JD text to 4,000. Longer imports remain visible in full and must be shortened before starting. Stop with Ctrl+C.

Extraction runs locally. Original uploaded files are not saved; the reviewed text is saved with the interview. Scanned PDFs need OCR before upload. Password-protected PDFs need an unlocked copy, and older Word `.doc` files must be saved as `.docx` or PDF. Review extraction carefully, especially columns and complex layouts.

## Voice conversation

Install the optional speech packages and download the models once:

```powershell
.\.app-venv\Scripts\python.exe -m pip install -r voice/requirements.txt
.\.app-venv\Scripts\python.exe -m voice.setup_models
.\.app-venv\Scripts\python.exe -m voice.setup_stt
```

Restart the app and use **Save text** after reviewing each document. Select **Voice**, click **Start interview**, and allow microphone access. For a keyboard interview, select **Text** instead. The interviewer speaks the current question in voice mode, listens to your English answer, transcribes it locally, and speaks the next question.

Open **History** to resume a saved interview. Refreshing the interview URL also restores the session. Click **Start voice** to resume speaking. The timer shows time since opening the session in this tab. **New** returns to a blank setup and leaves saved interviews available in History.

The question mode under **Settings** applies to both typed and spoken answers. Both default to **Quick guided questions**. Choose **Generate with interview model** to use the local language model. Retrying a saved answer in the text form keeps the original question strategy without opening the microphone.

Voice defaults to quick guided mode, which selects prepared prompts using keyword matches and simple follow-up rules. Choose model mode for slower custom generation. The microphone waits up to 20 seconds for sustained speech. After speech, the default pause is two seconds. Choose 1.5, 3, 5 or 8 seconds or finish manually. The browser estimates the room noise level. Whisper checks recorded audio, including short or quiet replies, before submission. The displayed response time measures submission to playback, excluding the silence countdown. **Finish answer** sends immediately. **Skip to answer** stops playback and opens the microphone. **Pause** releases the microphone and discards an unfinished recording. Hiding the tab also pauses voice. A submitted answer already being processed may still finish saving after Pause. Each recording is limited to two minutes and 20 MB. Unclear recognition triggers one spoken request to repeat, then offers correction or another recording if still unclear. Correcting an answer keeps voice active with the microphone muted until playback finishes. Headphones are recommended. The microphone is disabled during speech playback. Automatic spoken interruption is not implemented.

Speech runs locally with [Kokoro ONNX](https://github.com/thewh1teagle/kokoro-onnx) and [faster-whisper](https://github.com/SYSTRAN/faster-whisper) using the base.en model. No browser cloud speech service or paid API is used. Audio is processed in memory and not saved; answer transcripts are stored in the local interview database. Model downloads require internet during setup, not during inference. Recognition confidence checks reduce accidental submissions but cannot guarantee correct transcription.

The earlier full-model synthetic HTTP voice test passed (speech -> recognition -> interview model -> speech), including silence rejection. Two synthetic runs took 50.58 and 62.21 seconds from audio submission to response audio ready, excluding the configured end-of-answer pause. The latest run measured STT 3.63 s, interview generation 54.10 s, and TTS 4.48 s on CPU. These are individual checks, not percentile benchmarks. The interview model stays loaded for ten minutes to reduce repeated cold starts. This is a functional prototype, not yet a low-latency conversation. Real microphone capture, browser playback, room noise and echo still need a human demo check. Teams integration is not connected.

Quick mode prepares one likely question during playback and reuses its audio only when it matches the selected text. The server keeps up to 8 MB of synthesized speech in memory. Voice model mode uses a six-second inference socket timeout and switches to a guided prompt on timeout, invalid evidence or repetition. This is not an end-to-end deadline. Typed interviews can still use full generation. A saved voice answer retains its mode for retry.

## Interview behavior

- The plan covers professional skills, behavioral examples, hypothetical scenarios and HR. The opening question uses a recognized JD topic when available. Quick mode selects prepared questions. Model mode can fall back to the same prompts. Both use bounded guided follow-ups for team ownership, verification and outcomes when the next slot is in the same section.
- Say “Please repeat the question” to hear it again without using a question slot. After two replays, the interviewer waits for manual input. In Settings, enable **Review each transcript before sending** to check names, technical terms and numbers before submission.
- Open **Interview review** after completion for answer excerpts, guided follow-ups, literal JD term matches and a practice prompt when available. The JSON export includes the same review. Mentions alone do not establish competence. See the [interview audit](docs/INTERVIEW_AUDIT_2026-12-15.md) for tests and limitations.
- Questions use selected excerpts from the supplied documents and live answers. Source excerpts appear beneath each question and in the exported review record.
- Scenarios are labeled hypothetical. Resume statements are candidate claims, not independently verified facts.
- Generated question records are validated before display. Invalid source IDs, missing JD references, unlabeled scenarios, and malformed questions are rejected without consuming a turn. The candidate can retry.
- Source validation does **not** guarantee semantic correctness or eliminate hallucinations. Human review remains necessary. No live web retrieval is connected, and the model is instructed not to claim current facts or web verification.
- New sessions require resume, role and JD. Saved older sessions remain readable and use their original conversation flow.

The app uses local Ollama, not the experimental video-trained adapter. Model inference uses Ollama's [JSON chat output](https://docs.ollama.com/api/chat). Questions are displayed after record validation rather than streaming unvalidated model tokens. Local CPU generation may take tens of seconds.

## Project layout

| Folder | Purpose |
| --- | --- |
| `backend/` | Local interview server, grounding logic, and original recording analyzer |
| `frontend/` | Interview UI with separate HTML, CSS and JavaScript; original analyzer UI |
| `tests/` | Unit tests for interviews, grounding and dataset preparation |
| `scripts/` | Live smoke checks and synthetic behavioral evaluations |
| `training/` | Video inspection, transcription, review and supervised training tools |
| `docs/` | Evaluation findings, goal audit and cleanup record |
| `voice/` | Speech model setup, compatibility adapter, and synthesis checks |
| `uploads/`, `audio/`, `transcripts/` | Private original recordings and derived media |
| `database/`, `reports/` | Local saved sessions and evaluation outputs |
| `.training-venv/` | Working isolated training environment |
| `.app-venv/` | Local interview app environment, including PDF extraction |

Private recordings, databases, model weights and generated outputs are ignored by Git. The server binds to localhost and is intended for local single-user development. Multi-user authentication, production deployment, Teams integration, and comprehensive role validation are not implemented. No automatic hiring decisions are made.

## Verify

```powershell
.\.app-venv\Scripts\python.exe -m unittest discover -s tests -v
node --check frontend/interviewer.js
node --check frontend/voice.js
node --test tests/voice_frontend.test.cjs
.\.app-venv\Scripts\python.exe -m scripts.check_live_interviewer
.\.app-venv\Scripts\python.exe -m scripts.check_voice_loop
```

The live smoke check requires the server and Ollama, creates synthetic Python developer and accountant sessions, and checks all four categories, saved answers, source references and completion. It writes `reports/grounded_live_smoke.json`. Historical `evaluate_live_interviewer` and `evaluate_followups` scripts exercise the older flow without resume context; they are retained for regression comparisons, not evidence for the new grounded flow.

The full test suite requires the voice packages as well as the app packages. Frontend voice lifecycle tests simulate devices; they do not prove microphone/browser audio behavior. The voice smoke check creates a clearly labeled synthetic interview and writes `reports/voice_loop_smoke.json` plus synthetic speech WAVs under `voice/output/`. The Kokoro adapter corrects the pinned 0.4.7 wrapper's integer speed tensor when the downloaded ONNX export declares float speed. Browser recordings are decoded with a bounded PyAV resampler because newer PyAV removed an argument used by faster-whisper's built-in decoder.

## Video experiment

Seven questions visible in a recording were used in a completed 135M-model LoRA experiment. Training loss improved, but held-out transcript probes did not demonstrate useful adaptive follow-ups. No speaker labels were verified, and full spoken-dialogue training remains blocked on source review. See [training instructions](training/README.md), [goal audit](docs/GOAL_AUDIT.md), and [historical behavioral evaluations](docs/EVALUATION.md).
