# Cadence role and evidence checks

Measured locally on December 16, 2026. These results describe the application’s guided question flow. The local model weights are unchanged.

## Reproduce

Run from the repository root in PowerShell.

```powershell
.\.app-venv\Scripts\python.exe -m scripts.benchmark_generalization
.\.app-venv\Scripts\python.exe -m unittest discover -s tests -q
node --test tests/voice_frontend.test.cjs
```

The [fixture](../tests/fixtures/interview_roles.psv) contains a job title, industry, expected phrase and short English JD for each role. The expected phrase is used only by the evaluator. Each interview receives the same sparse résumé, “Assisted in relevant projects.” The candidate answers “I observed the process.” eight times. The [benchmark](../scripts/benchmark_generalization.py) runs the application’s session creation, guided provider, durable answer handling, and report code with a temporary SQLite database. No candidate files, audio, network or model calls are needed.

| Guided interview check | Result |
| --- | ---: |
| Distinct roles across 13 industry groups | 104 |
| Completed eight-question sessions following the category plan | 104/104 |
| Distinct full scripts | 104/104 |
| Interviews containing the fixture’s expected JD phrase | 104/104 |
| Extracted terms appearing in questions | 220/220 |
| Questions with a JD excerpt and no repeat detected within their interview | 832/832 |

The original six identical interviews now differ. For example, the marine biologist opener asks about identifying plankton species. The conservator opener asks about assessing pigment stability. The first run missed the solar designer’s “panel orientation” because an instruction filter rejected “annual output.” The filter was adjusted and the same set rerun. Treat this as a regression suite used during development.

## What the interviewer remembers

- Each extracted topic has a text span in the JD. If the phrase crosses two evidence chunks, the guided question links both. The model receives the selected focus and must mention it and cite its source.
- Question numbers in the review track literal mentions. Detail cues such as “verified” affect question selection. When an explicit denial is recognized, Cadence moves to another topic or asks about learning. A denial remains a routing cue throughout that interview.
- Memory is reconstructed from the saved dialogue and the answer being processed. A retry does not add another answer. Existing sessions without a stored role plan can derive one from the saved JD.
- Possible discrepancies between a résumé or earlier answer and the current answer can prompt one clarification when a technical or behavioral slot is available. An example is a claim about leading a restoration followed by “I only observed that restoration.” The review shows the two excerpts and any response. An unasked clarification remains available for human follow-up.
- The [additional tests](../tests/test_generalization.py) exercise injected instructions, excluded tools, ambiguous wording, sparse data, unsupported achievements and employers, contradictory answers, cross-chunk sources and model recovery.

## Limits

A unique script can still use the same question structure. The phrase checks measure coverage of short synthetic JDs. They cannot establish expert depth, truth, fair hiring outcomes, or accuracy on unseen documents. Extraction uses English patterns and can miss indirect wording, negation or uncommon formatting. A sentence may refer to a different project or a different level of experience. Check the transcript and the original documents before interpreting any flag. No automatic score or hiring decision is produced.

A separate local smoke check used the museum example with both Phi-3 Mini and Mistral selected. The ownership clarification bypassed inference. An ordinary answer with each model reached the six-second timeout and used the guided question about reversible treatments. This did not measure microphone capture, speech recognition, synthesis or successful free-form generation. Quick guided mode remains the preferred setting for live practice.

For a stronger evaluation, reserve fresh JDs and varied answer transcripts that have not been used for tuning. Have interviewers independently review question relevance, incorrect assumptions, missed clarifications and unnecessary probes before wider use.
