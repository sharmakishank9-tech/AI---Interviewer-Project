# Hands-free interviews

Select Voice and start the interview. Allow microphone access, wait for Listening, and answer in English. After each spoken question, Cadence listens, checks the transcript, submits one answer and plays the next question or follow-up. No action is required between ordinary questions. Text mode, optional transcript review and error correction still allow manual sending.

## Settings and audio checks

**Settings** in the header controls the question strategy and model for voice and text. **Voice settings** in the interview stage controls audio, caption size, extra thinking time and transcript review. Changes apply immediately. When browser storage is available, caption size, playback speed, thinking time and transcript review persist across reloads. Microphone selection lasts for the current page.

Choose **Test microphone** before an interview. Speak for up to eight seconds, then use the playback controls to listen. You can stop early once sound is detected. The check uses the same input and audio constraints as the interview. The test clip stays in the browser and is discarded when you change inputs, start a new test, close the dialog or leave the tab. Where recording is unavailable, only the level check may work. A positive signal can include background noise.

If **Quiet input detected** appears, play the test clip and check the input volume. If the meter stays flat during an interview, Cadence displays a hint after about four seconds without a signal. Check the headset mute switch. To try another microphone, choose **Stop voice → Voice settings**, select the input and replay a test. Choose **Start voice** to retry the same question. Stopping voice discards the unfinished recording.

**Preview interviewer** sends a fixed sample sentence to the host for synthesis. Change the speed to hear the difference. Opening settings during an interview keeps the current turn running. Watch the microphone notice. To change inputs or test again, use **Stop voice** first. This discards unfinished recordings.

## Live transcript and Next

Choose Standard or Large for live drafts. Off stops draft requests and keeps the manual Next button. The host still recognises the final answer for the interview. Short answers may finish before a preview arrives. Enable transcript review to inspect the final wording before submission.

While Listening, look under the question for **Live transcript**. The browser requests its first draft after about 1.5 seconds of detected speech with AudioWorklet, or 1.6 seconds on the recorder fallback. Recognition and the network add time. Short answers can finish before a preview arrives. The submitted text appears in **Transcript** below the interview.

Voice setup can start loading the local speech models when you type the role or open audio settings. This step sends an empty request and does not use the microphone. On the normal pause setting, segmented transcription begins at about one second of silence. Cadence continues listening and waits at least 1.75 seconds before automatic submission. The timer can extend for unfinished phrases or longer pauses. **Next** remains available. During playback, Cadence can prepare audio for a possible guided or model question. Cadence reuses audio only when the selected question matches exactly.

Pause to let Cadence advance automatically. Once speech is detected, **Next** lets you finish immediately, including during Extra thinking time. The microphone turns off while the host checks the complete recording. If you continued speaking during recognition, both parts are processed in order. Repeated clicks cannot submit the answer twice. Review mode, unclear speech and voice commands still apply.

The browser keeps up to six seconds of recent microphone audio in memory for captions. Overlapping drafts replace partial words as more audio arrives. The preview shows the most recent phrase during long, uninterrupted speech. Browsers without AudioWorklet use short, complete recordings instead. Preview audio travels to the same host as the final audio. A busy recogniser can skip a draft. Only the original recording supplies the final transcript or triggers a command. Turning captions off stops preview requests.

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

With Chrome, the Node Playwright package, the project Python environment and local speech models installed, run `node scripts/check_voice_browser.cjs` from the project root. The test uses a temporary server and database, generated speech and a synthetic microphone. It checks local replay, voice preview, both settings dialogs, live drafts, transcript correction, hands-free submission, a mobile viewport, silent input and denied permission. A physical microphone and room conditions still require a separate check.

Run `node --test tests/voice_frontend.test.cjs` for simulated recording, delayed recognition, multi-part answers, microphone release, silence, review and four consecutive hands-free turns. Run `.\.app-venv\Scripts\python.exe -m unittest discover -s tests -q` for the server checks.

On December 17, 2026, five Kokoro clips passed through the browser activity logic and the local transcription endpoint. They covered a short yes, a request for time, a sentence ending in “because”, a complete answer and a repeat request. Recognition took 1.72–3.90 seconds in these samples. The test used synthetic WAV audio and simulated microphone levels. It does not measure full response latency or prove performance with physical microphones, accents, room noise or different browser encoders.
