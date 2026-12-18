# Hands-free interviews

Select Voice and start the interview. Allow microphone access, wait for Listening, and answer in English. After each spoken question, Cadence listens, checks the transcript, submits one answer and plays the next question or follow-up. No action is required between ordinary questions. Text mode, optional transcript review and error correction still allow manual sending.

## Live transcript and Next

While Listening, look under the question for **Live transcript**. On longer answers the browser starts requesting a draft after about three seconds of speech. Allow time for local transcription. On short answers the text may appear only at the pause. The submitted text appears in **Transcript** below the interview.

Pause to let Cadence advance automatically. Once speech is detected, **Next** lets you finish immediately, including during Extra thinking time. The microphone turns off while the host checks the complete recording. If you continued speaking during recognition, both parts are processed in order. Repeated clicks cannot submit the answer twice. Review mode, unclear speech and voice commands still apply.

The browser uses a second recorder on the same stream for short previews. Preview audio travels to the same host as final audio. The host skips a draft when recognition is busy. If the browser cannot run a second recorder, the first transcript appears at a pause. Previews can miss words and never trigger commands or become saved answers. The original recording supplies the final text.

## Why Cadence waits

A speaker can pause to think in the middle of a sentence. [Raux and Eskenazi’s endpointing research](https://aclanthology.org/W08-0101/) found that timing and meaning both help determine when a turn ends. [LiveKit’s turn-taking guide](https://docs.livekit.io/agents/logic/turns/tuning/) also describes varying the delay with observed pauses. Cadence uses these ideas with local English phrase rules. It does not use a separate model for predicting the end of a sentence.

The browser estimates activity from the microphone level and a rolling noise floor. It begins transcription after about 1.1 seconds of quiet and continues recording while the host runs [faster-whisper with Silero voice activity detection](https://github.com/SYSTRAN/faster-whisper#vad-filter). The first possible submission is about 1.75 seconds after detected speech, once recognition has also finished. Longer pauses followed by speech increase that minimum up to 3.5 seconds in the current voice session. Extra thinking time starts at 3.5 seconds. A phrase ending in words such as “because” gets at least 4.5 seconds. These are tuning choices, not measured guarantees.

The [MediaStream Recording specification](https://www.w3.org/TR/mediastream-recording/) permits individual recorder fragments that cannot be played independently. Cadence closes a complete recording at a likely boundary and starts a continuation recorder on the same stream. It recognizes completed files in order and combines their text before submitting a single answer. Only the host processes the audio. In a remote test that means speech travels over the tester connection. Closing the tab or stopping voice can cancel an unfinished turn but cannot retract a request already accepted by the server.

## Controls and limits

- “Give me a moment” or “Let me think” buys time without consuming a question. “Please repeat the question” replays the question up to twice.
- Say “Stop voice” on its own or use the footer control for immediate microphone release. Spoken commands depend on successful transcription.
- The microphone is muted during interviewer playback. Wait for Listening before replying. Use headphones in rooms with echo.
- Silence without a reply turns off the mic after about 35 seconds. A turn is capped near two minutes and 20 MB. A possible cutoff or an uncertain combined transcript goes to review. A single unclear recording gets a spoken retry before correction.
- Background conversation can trigger recognition. A sufficiently long pause after a complete phrase can still finish an answer. Use Extra thinking time or transcript review if needed.

## Verification

Run `node --test tests/voice_frontend.test.cjs` for simulated recording, delayed recognition, multi-part answers, microphone release, silence, review and four consecutive hands-free turns. Run `.\.app-venv\Scripts\python.exe -m unittest discover -s tests -q` for the server checks.

On December 17, 2026, five Kokoro clips passed through the browser activity logic and the local transcription endpoint. They covered a short yes, a request for time, a sentence ending in “because”, a complete answer and a repeat request. Recognition took 1.72–3.90 seconds in these samples. The test used synthetic WAV audio and simulated microphone levels. It does not measure full response latency or prove performance with physical microphones, accents, room noise or different browser encoders.
