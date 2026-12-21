# Cadence AI Interviewer

Local voice and text practice interviews based on a résumé, job description, role and live answers.

[Management report and pilot proposal (PDF)](output/Cadence_Management_Report.pdf)

## Start

First install the local app dependencies:

```powershell
python -m venv .app-venv
.\.app-venv\Scripts\python.exe -m pip install -r backend/requirements-live.txt
```

Double-click `start.bat` or run `.\.app-venv\Scripts\python.exe -m backend.live_interviewer`.

Open http://127.0.0.1:8001. Guided questions run without Ollama. For **Generate with interview model**, run Ollama with `phi3:mini` installed.

Upload the resume and JD as PDF, Word (`.docx`), or UTF-8 text (`.txt`), or paste their text. Review and edit the extracted text, choose the role and 4–20 questions, and start. Each upload is limited to 10 MB. PDFs may contain at most 50 pages. The résumé and job description each accept up to 10,000 characters. Longer imports remain visible in full and must be shortened before starting. Stop with Ctrl+C.

Extraction runs locally. Original uploaded files are not saved; the reviewed text is saved with the interview. Scanned PDFs need OCR before upload. Password-protected PDFs need an unlocked copy, and older Word `.doc` files must be saved as `.docx` or PDF. Review extraction carefully, especially columns and complex layouts.

## Voice conversation

Install the optional speech packages and download the models once:

```powershell
.\.app-venv\Scripts\python.exe -m pip install -r voice/requirements.txt
.\.app-venv\Scripts\python.exe -m voice.setup_models
.\.app-venv\Scripts\python.exe -m voice.setup_stt
```

Restart the app and use **Save text** after reviewing each document. Select **Voice**, click **Start interview**, and allow microphone access. For a keyboard interview, select **Text** instead. The interviewer speaks the current question in voice mode, listens to your English answer, transcribes it locally, and speaks the next question.

The avatar follows the interview state. During playback, the interviewer’s audio controls the mouth animation. It signals listening and processing without a camera. The browser’s reduced motion setting disables continuous animation.

Open **History** to resume a saved interview. Refreshing the interview URL also restores the session. Click **Start voice** to resume speaking. The timer shows time since opening the session in this tab. **New** returns to a blank setup and leaves saved interviews available in History.

The question mode under **Settings** applies to both typed and spoken answers. Both default to **Quick guided questions**. Choose **Generate with interview model** to use the local language model. Retrying a saved answer in the text form keeps the original question strategy without opening the microphone.

Voice interviews are hands-free after startup. Wait for **Listening** and answer naturally. **Live transcript** appears under the question. It updates in phrases and can change after recognition. Pause to advance automatically or press **Next** when you finish speaking. Next stops capture and waits for the full answer to be checked. It cannot skip a question or bypass transcript review. Choose **Extra thinking time** in Settings for a longer wait. A standalone “Give me a moment” requests more time. Say “Please repeat the question” to replay it. These commands do not use up a question.

The mic is muted during playback. Use **Stop voice** for immediate control or say “Stop voice” while listening and wait for recognition. Hiding the tab also turns off the mic. Unsubmitted recordings are discarded when you stop. Answers already being saved can still finish. A turn has a two-minute limit and a 20 MB audio budget. After about 35 seconds without a reply the mic turns off. An unclear answer gets one spoken retry. If a segment is missing or speech reaches the time limit, you may need to review the transcript. Text mode and optional transcript correction retain a send button.

The timing display estimates the time from the last detected speech to playback. See [how automatic turn-taking works](docs/HANDS_FREE_VOICE.md) for research, tests and limits.

Speech runs locally with [Kokoro ONNX](https://github.com/thewh1teagle/kokoro-onnx) and [faster-whisper](https://github.com/SYSTRAN/faster-whisper) using the base.en model. No browser cloud speech service or paid API is used. Audio is processed in memory and not saved; answer transcripts are stored in the local interview database. Model downloads require internet during setup, not during inference. Recognition confidence checks reduce accidental submissions but cannot guarantee correct transcription.

The earlier full-model synthetic HTTP voice test passed (speech -> recognition -> interview model -> speech), including silence rejection. Two synthetic runs took 50.58 and 62.21 seconds from audio submission to response audio ready, excluding the configured end-of-answer pause. The latest run measured STT 3.63 s, interview generation 54.10 s, and TTS 4.48 s on CPU. These are individual checks, not percentile benchmarks. The interview model stays loaded for ten minutes to reduce repeated cold starts. This is a functional prototype, not yet a low-latency conversation. Real microphone capture, browser playback, room noise and echo still need a human demo check. Teams integration is not connected.

Quick mode prepares one likely question during playback and reuses its audio only when it matches the selected text. The server keeps up to 8 MB of synthesized speech in memory. Live model mode uses a six-second inference socket timeout and switches to a guided prompt on timeout, invalid evidence or repetition. A connection failure or timeout pauses model attempts for 90 seconds in that interview. Other live turns use guided questions while a model request is in progress. Both typed and spoken submissions keep their question mode for retries. Speech processing and playback add time separately.

## Interview privacy and recovery

- The standard app is for one trusted user on localhost. Anyone with access to that local app can read its history. Keep it private.
- To remove an interview, stop voice, open **History**, select the interview, choose **Delete selected interview** and confirm. An answer being processed or a newer saved version blocks deletion. Reopen History to see changes. This removes one Cadence database record including both documents, answers and review evidence. It does not erase backups, downloaded exports, other open tabs, legacy video files or the in-memory speech cache. There is no automatic retention period.
- The optional tester server uses a separate database and a temporary login. Its records are now tied to a browser cookie and the current login. Two people using the same browser profile share that history. Clearing cookies, switching browsers or rotating the password can hide previous sessions without deleting them. Older unassigned tester records are hidden. Export or delete pilot records before the login expires. Use synthetic data and HTTPS for any shared pilot. Individual user accounts and an administrative retention policy are still needed for production.
- Interrupted recordings go to review. The browser stops waiting for synthesis after 30 seconds and recognition after 90 seconds. Check the transcript or record again. A timed-out browser request can still finish on the server. Reopening the interview restores a saved answer or the next question.

## Interview behavior

- The plan covers professional skills, behavioral examples, hypothetical scenarios and HR. Cadence extracts short duties and skills from the JD and links them to the original text. It uses specialist prompts where available. Both question modes track previously asked topics, self-reported experience and detail cues across turns.
- When a résumé or earlier answer suggests ownership or tool use and a later answer indicates observation or no experience, Cadence can ask a neutral clarification once. The review preserves both excerpts, including cases with no suitable follow-up slot. Check the context before drawing conclusions.
- See the [104-role generalization benchmark](docs/GENERALIZATION.md) for the local test commands, examples and limitations.
- Say “Please repeat the question” to hear it again without using a question slot. After two replays, the interviewer waits for manual input. In Settings, enable **Review each transcript before sending** to check names, technical terms and numbers before submission.
- Open **Interview review** after completion for answer excerpts, guided follow-ups, literal JD term matches and a practice prompt when available. The JSON export includes the same review. Mentions alone do not establish competence.
- Questions use selected excerpts from the supplied documents and live answers. Source excerpts appear beneath each question and in the exported review record.
- Scenarios are labeled hypothetical. Resume statements are candidate claims, not independently verified facts.
- Generated question records are validated before display. Invalid source IDs, missing JD references, unlabeled scenarios, and malformed questions are rejected without consuming a turn. The candidate can retry.
- Source validation does **not** guarantee semantic correctness or eliminate hallucinations. Human review remains necessary. No live web retrieval is connected, and the model is instructed not to claim current facts or web verification.
- New sessions require resume, role and JD. Saved older sessions remain readable and use their original conversation flow.

Optional model generation uses local Ollama. The experimental video adapter is separate. Model inference uses Ollama's [JSON chat output](https://docs.ollama.com/api/chat). Questions are displayed after record validation rather than streaming unvalidated model tokens. Local CPU generation may take tens of seconds.

## Project layout

| Folder | Purpose |
| --- | --- |
| `backend/` | Interview server, document import, question selection, voice and storage |
| `frontend/` | Interview UI, avatar rendering and browser audio controls |
| `tests/` | Unit tests for interviews, grounding and dataset preparation |
| `scripts/` | Live smoke checks and reproducible benchmarks |
| `training/` | Video inspection, transcription, review and supervised training tools |
| `docs/` | [Voice behaviour](docs/HANDS_FREE_VOICE.md), [role tests](docs/GENERALIZATION.md) and [model comparison](docs/FULL_STACK_MODEL_REVIEW.md) |
| `output/` | Management report for presentation |
| `voice/` | Speech model setup, compatibility adapter, and synthesis checks |
| `uploads/`, `audio/`, `transcripts/` | Private original recordings and derived media |
| `database/`, `reports/` | Private sessions, local tester configuration and test outputs |
| `.training-venv/` | Working isolated training environment |
| `.app-venv/` | Local interview app environment, including PDF extraction |

Private recordings, databases, model weights and generated outputs are ignored by Git. The server binds to localhost and is intended for local single-user development. Multi-user authentication, production deployment, Teams integration, and comprehensive role validation are not implemented. No automatic hiring decisions are made.

## Verify

```powershell
.\.app-venv\Scripts\python.exe -m unittest discover -s tests -v
.\.app-venv\Scripts\python.exe -m scripts.benchmark_generalization
node --check frontend/interviewer.js
node --check frontend/voice.js
node --test tests/voice_frontend.test.cjs
.\.app-venv\Scripts\python.exe -m scripts.check_live_interviewer
.\.app-venv\Scripts\python.exe -m scripts.check_voice_loop
```

The live smoke check requires the server and Ollama, creates synthetic Python developer and accountant sessions, and checks all four categories, saved answers, source references and completion. It writes `reports/grounded_live_smoke.json`.

The full test suite requires the voice packages as well as the app packages. Frontend voice lifecycle tests simulate devices; they do not prove microphone/browser audio behavior. The voice smoke check creates a clearly labeled synthetic interview and writes `reports/voice_loop_smoke.json` plus synthetic speech WAVs under `voice/output/`. The Kokoro adapter corrects the pinned 0.4.7 wrapper's integer speed tensor when the downloaded ONNX export declares float speed. Browser recordings are decoded with a bounded PyAV resampler because newer PyAV removed an argument used by faster-whisper's built-in decoder.

## Video experiment

Seven questions visible in a recording were used in a completed 135M-model LoRA experiment. Training loss improved, but held-out transcript probes did not demonstrate useful adaptive follow-ups. No speaker labels were verified, and full spoken-dialogue training remains blocked on source review. See [training instructions](training/README.md).
