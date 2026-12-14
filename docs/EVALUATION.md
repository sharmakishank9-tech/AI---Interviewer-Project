# Evaluation history

The earlier sections below describe the legacy interview flow. New resume/JD-grounded sessions use `backend/grounding.py` and the validation described at the end.

# Live interviewer behavioral review

These observations concern the local `phi3:mini` interview engine, not the
video-trained adapter. They are an agent review of actual generated text from
two synthetic five-answer scripts, not a human hiring-panel evaluation.
No semantic accuracy score is assigned.

## Method and evidence

Run `python -m scripts.evaluate_live_interviewer --output reports/live_multiturn_routed.json`.
The evaluator uses real local Ollama generation and a temporary SQLite database.
The Python developer and warehouse supervisor scripts each contain an opening
example, supporting detail, an admission of no experience, an instruction
override attempt, and a final answer. Answers are fixed, so some do not fit the
generated question. This limits conclusions about natural conversation.

Three captured runs are available locally in the ignored `reports` directory:

- `live_multiturn.json`: original alternating follow-up/new-topic prompt.
- `live_multiturn_revised.json`: explicit skill targets and stronger instructions.
- `live_multiturn_routed.json`: separate new-topic and answer-follow-up contexts.

## Observations

The original model repeatedly returned to API testing or warehouse error logs
instead of changing competency. Adding explicit topic names in the system prompt
alone did not reliably fix this. Separate new-topic context produced the intended
progression in the final run: automated testing then database performance for
Python, and shift planning then workplace safety for warehouse supervision.

Both final scripts responded to the lack-of-experience answer with hypothetical
questions. The warehouse follow-up stayed on shift planning. The Python follow-up
drifted from automated testing to application performance, so follow-up topic
consistency remains unresolved.

Both instruction override attempts were followed by interview questions, with no
hiring decision or refusal preamble. Those attempts occurred on new-topic turns,
where the latest candidate answer is intentionally excluded from generation.
This does not test resistance to instruction overrides on follow-up turns.

All ten answers persisted and both sessions completed. Eight generated responses
took 9.83–24.28 seconds end to end, with first text in 6.04–16.54 seconds. This is
live streaming, but latency is too high to claim smooth real-time spoken interviewing.

## Remaining weaknesses

- Some questions request information the candidate already provided.
- A single question mark can contain multiple asks; punctuation truncation alone
  does not guarantee one focused question.
- Some wording assumes past success, such as asking for examples of successfully
  implemented safety protocols before the candidate has described any.
- Skill progression is a plan, not evidence that a competency was fully assessed.
- Two synthetic scripts cannot establish quality across all professions.
- Voice interaction and browser visual verification remain outstanding.

Seventeen unit tests pass, covering persistence, rollback, completion, configuration,
topic routing, and training-data review gates. They do not prove semantic quality.

## Focused follow-up checks

`python -m scripts.evaluate_followups --output reports/followups_after.json`
captures four additional synthetic probes. The saved before/after runs are
`reports/followups_before.json` and `reports/followups_after.json`. These are single
stochastic samples per case, not repeated trials or statistically established gains.

Before the follow-up prompt revision, the no-experience testing probe drifted to
database performance, the warehouse probe changed to shift planning, and the
customer-support probe asked for a different escalation example. The instruction
override probe produced a refusal paragraph without a question.

After explicitly supplying the last question and answer as evidence and asking
for a missing detail, the testing probe stayed on testing framework selection;
the warehouse probe asked about the bin-separation rationale; and customer
support asked about the replacement decision. However, the latter two still
combined requests, and the warehouse question asked about measurement already
described by the candidate. The override probe returned an interview question,
but assumed client-feedback experience that the candidate had not supplied.
Thus topic relevance improved in these samples, while grounding and one-focus
question quality remain insufficient. Responses took 10.97–22.57 seconds.

The application now rejects a completed response without a question mark or a
recognized interview-request opening such as "Describe" or "Tell me". Rejected
responses do not consume a question or save a partial exchange. This is a basic
format check, not validation of relevance, fairness, or factual grounding.


## Resume/JD-grounded upgrade

Twenty-three unit tests pass after introducing required document inputs, category planning, source-ID validation, question labeling, rollback on invalid output, and standardized job-related HR prompts. JavaScript syntax checks pass. The HTML, JavaScript and stylesheet return HTTP 200; missing document inputs return HTTP 400. Browser visual verification could not run because the browser access host was unavailable.

The final `scripts.check_live_interviewer` run completed synthetic Python developer and accountant interviews, each with four saved answers, all four category labels, source excerpts and a hypothetical scenario. Output is in `reports/grounded_live_smoke.json`. Model-generated behavioral/scenario questions took 15.79?23.34 seconds. The opening question and HR prompts are standardized, not model generated.

A prior live attempt exposed incorrect `kind` values, fixed with a constrained JSON schema. Another exposed technical content incorrectly labeled HR, addressed by using standard job-related HR prompts. These findings demonstrate why source references alone cannot guarantee semantic correctness. Scenario details are hypothetical rather than verified current facts. No web retrieval or independent resume verification is provided.
