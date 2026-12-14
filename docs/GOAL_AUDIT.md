# Goal completion audit

The full goal is not achieved. App prompt improvements do not replace learning
interviewer conversation patterns from the supplied recordings.

| Requirement | Evidence checked | Current conclusion |
| --- | --- | --- |
| Inspect three local recordings | Audio audit records two audible videos and one silent video; visual references include timestamped frames | Inspected; silent recording excluded with user authorization |
| Prepare reviewed or clearly flagged speaker data | Review JSON contains 40 and 50 segments, all `speaker: unknown`, all unapproved | Uncertainty is explicitly flagged; usable speaker-labeled conversation targets are still missing |
| Hold out a recording | Separate experiment manifests identify disjoint source videos | Question-style split exists; spoken-dialogue train/eval files do not exist |
| Implement supervised training and evaluation | `prepare.py`, `train.py`, `train_question_style.py`, preparation tests, saved adapter and report | Implemented; limited question-style run completed |
| Train from verified source material | Seven visually verified question targets; authored topic inputs; 21 steps, 120 adapter tensors changed, adapter reload verified in report | Actual narrow fine-tune, not conversation-pattern training |
| Evaluate learned conversational behavior | Two unscored held-out-video probes continued the transcript instead of generating useful follow-ups | Failed to demonstrate adaptive interviewing; no gold interviewer targets or held-out accuracy |
| Run a live interviewer | Local streaming app, saved sessions, synthetic mock interview reports | Functional text prototype using existing Ollama model, not the trained adapter |
| Support all job roles reliably | Arbitrary role configuration; only a few synthetic role probes | Broad model quality unverified; repetition, unsupported assumptions, and topic drift remain |
| Real-time interaction | Streaming output; measured generation times often 10–24 seconds | Interactive text works; smooth spoken real-time behavior is not established |
| Avoid unsupported training/speaker claims | Separate provenance, unapproved review labels, explicit evaluation limitations | No claim of verified speakers or learned conversation accuracy |

## Required source review

For the video-only conversation experiment, identify actual audible interviewer
turns and their surrounding candidate answers in both selected recordings. The
local `review.html` tool supports listening and editing the review JSON. A clear
question timestamp in each video would anchor that review; it would not itself
approve all remaining segments. The dataset builder must continue rejecting
unknown labels and one-sided conversations.

Neither more epochs on seven document questions nor synthetic examples labeled
as recorded dialogue can supply the missing conversational evidence. The
existing adapter and prototype remain available while source review is pending.
