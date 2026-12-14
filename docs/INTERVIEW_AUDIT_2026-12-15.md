# Cadence AI interview audit · 15 December 2026

**Recommendation** — Pilot with a trainer and synthetic candidates. Review accuracy and coverage before relying on the system for real interviews. Keep the tester environment restricted to one trusted tester at a time. A shared login does not isolate interview histories.

## Interview design

[OPM’s structured interview training, slides 19–21](https://www.opm.gov/policy-data-oversight/assessment-and-selection/structured-interviews/structured-interviews.pdf) recommends neutral probes for unclear personal contributions. [OPM’s question design guidance](https://www.opm.gov/frequently-asked-questions/assessment-policy-faq/structured-interviews/how-do-i-create-structured-interview-questions/) distinguishes the context, action and result. [UK guidance on structured interviews](https://www.gov.uk/government/publications/use-fair-and-structured-interview-techniques/use-fair-and-structured-interview-techniques) emphasizes consistent core questions and predefined evaluation criteria. Cadence preserves section order and uses a small bank of guided probes. It still varies questions by candidate and has no calibrated scoring rubric. Use it for practice and human review.

[LiveKit’s turn-taking guidance](https://docs.livekit.io/agents/logic/turns/tuning/) describes the trade-off between response delay and cutting someone off. The current local recorder measures signal level and uses a configurable silence window. It cannot reliably tell a thinking pause from a completed answer. Manual Finish remains available. No hosted service or paid model was added.

## Reproduced issues and changes

| Priority | Observation | Change and check |
| --- | --- | --- |
| High | Replaying request 1 after eight completed turns returned question 2 to the client. Every receipt included a historical session snapshot. | Return the current state on a matching retry. Keep only the answer and turn number in each receipt. Reject changed payloads. The same synthetic session serialized to 31,815 bytes before and 5,118 after the changes. This is one example, including changes to questions. |
| High | A valid JD ID allowed an invented savings figure, a made-up 50% improvement and a marital-status question through the validator. | Reject selected personal and leading phrases, quantities and recognized topics absent from cited text. In the live model path a rejection falls back to guided questions. These conservative filters can reject legitimate numeric questions and miss paraphrases or invented names. |
| High | A stale browser tab could leave an old draft in the next question’s answer field. One slow session also blocked all other submissions. | Separate conflicting drafts from the answer field, retain the pending question strategy, and gate concurrent generation by interview ID. The concurrency test blocks a provider and verifies that another interview can finish a turn. |
| Medium | “We built pipelines” and a quantified individual result both triggered the same verification prompt. Spark, Kubernetes and ETL were ignored by the prior vocabulary. | Use one guided probe per example when the next slot allows it. Ask for ownership, a check or an outcome. Switch to a new prompt when the answer supplies evidence. Expand exact topic matching, add task-specific technical prompts and preserve source excerpts across chunk boundaries. |
| Medium | Asking for a repeat could consume a turn. Plausible but incorrect transcripts could be sent immediately. | Recognize standalone English replay commands, allow two automatic replays, then wait for manual input. Offer optional transcript review before submission. No extra inference is needed. |
| Medium | Export contained raw exchanges but gave no quick way to discover missed JD topics. | The review shows section counts, first-answer excerpts, question references for matched terms and optional practice prompts. Unmentioned terms can guide the next mock. No suitability ranking is generated. |

## Verification

Run the following commands from the repository root.

```powershell
.\.app-venv\Scripts\python.exe -m unittest discover -s tests -q
node --test tests/voice_frontend.test.cjs
```

The audit tests exercise completed guided interviews at every supported length from 4 to 20, category order, distinct prompts, citations, evidence excerpts, fallback and replay behavior. A separate eight-answer synthetic Financial Analyst interview produced two questions per category and probes at Q2 and Q4. Its review showed that variance analysis never appeared explicitly. Topic matching uses a fixed vocabulary and exact terms. A synonym may go undetected, and a term in a negative statement still counts as a mention.

Local Kokoro speech was passed directly into faster-whisper in memory. First synthesis took 5.75 seconds and first transcription took 2.24 seconds. The second and third transcriptions took 1.49 and 1.27 seconds. The repeat request and SQL were retained. Spoken “fourteen point two percent” became “14.2%”. These three clips do not measure browser latency, accent coverage, room noise or microphone accuracy.

## Next pilot

1. Have a trainer approve one shared question set and sample answer criteria for a single role. Record disagreement between two human reviewers before designing any score.
2. Test quiet and conversational voices, natural pauses, numbers and acronyms with consent. Track cutoffs, transcript corrections, repeat requests and time from Finish to audible playback separately.
3. Before expanding beyond a single trusted tester, isolate records by user and add a retention and deletion workflow. Keep private résumés and transcripts out of shared demos.
