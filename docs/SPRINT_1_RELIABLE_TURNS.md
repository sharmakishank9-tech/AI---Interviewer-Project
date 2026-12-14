# Sprint 1 — reliable turns

Answers are now persisted in `pending_turn` before model inference. The response stream first emits `accepted`, allowing the UI to show “Answer saved.” A refresh can recover the saved answer; the text panel offers **Retry saved answer**. Voice capture is disabled while a saved answer awaits generation. A retry generates the response without adding a second candidate answer.

Every HTTP answer request requires `request_id`, `turn_id` (the question number), and `version`. Old custom clients must update. Completed requests have durable receipts; replaying a request returns its saved result. Different content under the same request ID, stale versions, and stale question numbers are rejected. Conditional SQLite updates prevent a stale worker from overwriting a newer session. Existing sessions begin at version zero and need no database schema migration.

Question output is buffered until the completed turn is saved. Exact and high textual-similarity duplicates are rejected. Grounded generation gets at most two attempts, then selects an unused standard fallback from the planned category. Fallbacks are generic, explicitly labeled, and carry no fabricated source references. If none is available, or model generation fails, the answer remains pending for retry. This is textual repetition protection, not a guarantee against semantically repeated or unsupported questions. Templates still need trainer review for individual roles.

Failures and successful generation timings are recorded in `turn_events`; the most recent successful event is also available as `last_turn_event`. The existing single-process generation lock remains. This is not a multi-worker deployment implementation.

## Validation

- 46 Python tests pass, including seven new reliability tests.
- Seven simulated voice lifecycle tests pass; JavaScript syntax checks pass.
- An isolated HTTP test injects a model outage, closes and reopens the HTTP server against the saved database, retrieves the pending answer, retries, replays that request, and rejects a stale tab. It verifies exactly one question advancement.
- A lost-response test closes the stream after the completed result is durable, then retrieves it by replaying the request ID.
- Conditional-write and duplicate-generation tests cover stale workers and bounded fallback behavior.

These are deterministic failure-injection tests, not a new live-model quality benchmark. Actual browser refresh/click behavior has not been visually verified. The earlier latency, speech-recognition, and follow-up-controller findings remain open. Additional regeneration may increase latency when a duplicate is produced. Refresh the browser before using the updated API.
