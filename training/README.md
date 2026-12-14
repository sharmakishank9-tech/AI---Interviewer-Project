# Interview-pattern training experiment

This workflow adapts an existing instruction model using verified interviewer turns. It does not train directly on video frames, infer candidate suitability, or automatically approve transcript labels.

## Current source limitations

The owner has approved a two-recording experiment. Fresh Small English Whisper transcription produced 40 and 50 segments from the two audible recordings. The third recording (`b0ac28e7-d61a-4de9-b9d3-b500698e662f`) has completely silent decoded audio (261.317 seconds, zero RMS and peak), confirmed from both the MP4 and saved WAV. It is excluded from this experiment and preserved on disk; a replacement is no longer required. The audible transcripts contain apparent coaching, candidate questions, transcription errors, and long gaps. They do not establish reliable two-speaker interview turns. Never label every question as an interviewer question. Verify the audio and remove personal details before approving examples.

The original `venv` references a missing Python installation. A separate `.training-venv` has been created without changing it. The detected GPU is Intel UHD 620; CUDA training is unavailable on that GPU. The separate seven-example, 135M-parameter LoRA experiment completed on CPU in 24.69 seconds of reported training runtime; that is not a benchmark for larger conversation training. The owner confirms both participants are audible; the saved transcripts alone are insufficient to identify their turns.

A targeted recovery probe checked 02:45–02:50, 04:15–04:20, and 04:20–04:25 in the first audible recording. Disabling voice-activity filtering and amplifying the centered signal produced no usable interviewer question (one isolated word and two empty outputs). This does not establish that the interviewer is absent everywhere. `training/probe_audio.py` reproduces the probe; its unapproved diagnostic output is stored separately in `training/data/quiet_audio_probe.json` and is never added to training examples. A clear interviewer timestamp or verified speaker labels are still needed.

## Direct visual inspection

`inspect_video.py` extracts timestamped frames from the two audible recordings without changing their source videos. Sampled frames from the shorter recording show a video call; frames from the longer recording show a shared resume and an interview-preparation document. Direct inspection of 31:15–31:55 in the longer recording recovered seven readable behavioral interview questions, covering introduction, technical problem-solving, learning, performance, teamwork, deadlines, and proactive problem-solving.

The private artifact `training/data/visual_question_reference.json` records exact question wording and frame timestamps. These are verified **on-screen document questions**, not verified spoken turns. In the original spoken-dialogue experiment, the longer video is reserved for evaluation and this artifact is not ingested by its training builder. In the separately authorized question-style experiment described below, the longer video supplies the seven training targets and the shorter video supplies unscored probes. Candidate resume details and example answers were not copied into the visual reference. The visual discovery provides useful source material but does not establish speaker labels or prove adaptive follow-up behavior.

```powershell
.\.training-venv\Scripts\python.exe training/inspect_video.py --video-index 1 --seconds 1875 1910 1915 --document-only
```

## Prepare locally

From the repository root:

```powershell
python training/prepare.py inventory
python -m unittest tests.test_prepare -v
```

Regenerate transcripts from the recordings using the isolated environment:

```powershell
.\.training-venv\Scripts\python.exe training/transcribe.py --model small.en
```

This downloads model weights on first use, processes audio locally, writes fresh transcripts to `training/data/transcripts`, and preserves the original saved transcripts. It refreshes only review files with no approved turns. Open `training/review.html` in a browser, select a video and its review JSON, and listen while editing. Download the reviewed JSON and replace the matching file under `training/data/review`. Do not mark labels verified based on punctuation alone.

Inventory creates `training/data/review/<recording-id>.json` without overwriting existing review work. These private files are ignored by Git. Each turn starts with unknown speaker and `approved: false`. Correct text, split mixed-speaker segments, label `interviewer` or `candidate`, and approve only after listening. Set recording-level `suitable_interview` and `approved` only for actual usable interview conversations. An empty transcript must be transcribed first; no missing speech is invented.

```powershell
python training/prepare.py build --recordings 6893fc4a-1285-40b8-8284-bc5815e59447 695adca9-eb8d-4b93-8920-cc7fb8682b38 --held-out 695adca9-eb8d-4b93-8920-cc7fb8682b38
```

This selects the first audible recording for training and holds out the second for evaluation. Only the two selected recordings require review; the silent third does not participate. The builder requires at least two distinct recordings and a held-out ID in the selection. Overlapping windows from one recording must never appear in both splits. It refuses unknown speakers, unapproved turns, one-sided material, and exact duplicated examples across splits. With one training conversation and one evaluation conversation, results are exploratory and cannot establish general interviewing quality.

## Train only after review

### Completed separate question-style experiment

The user authorized the limited question-style experiment, which has now been trained and evaluated. `python training/prepare_question_style.py` prepares seven examples under `training/data/question_style/preview.json`. Each target is exact, visually verified question text; each input is an explicitly authored topic instruction, not a reconstructed candidate answer. This separate experiment uses the longer recording for training and the shorter recording for unscored response probes. It reverses the original spoken-dialogue split and must not be combined with that experiment's metrics. No speaker labels have been approved by this process.

`train_question_style.py` trained SmolLM2-135M-Instruct with LoRA for three epochs (21 optimizer steps). Training-set loss fell from 1.7039 to 1.4687; 120 adapter tensors changed, and the saved adapter reload was verified. This is in-sample fitting, not held-out accuracy. Topic prompts became shorter questions, but transcript probes failed to produce useful follow-ups. The adapter is experimental and is not the live application's model. Metrics, complete output comparisons, provenance, and the adapter are in `training/output/question_style/`.

```powershell
.\.training-venv\Scripts\python.exe training/ask_question_style.py "technical problem-solving"
```

The original spoken-dialogue fine-tuning workflow below remains unrun and still requires verified turns. The question-style experiment does not remove that requirement or establish broad interviewing ability.

Use a Python environment supported by the training dependencies. The isolated Python 3.14 environment installed successfully; `requirements-lock.txt` records the installed versions. The nine preparation tests and an offline synthetic one-step LoRA smoke test pass. This proves the training mechanism runs, not that the recordings have trained a model. Select a small instruction model appropriate to available RAM and its license; Ollama inference model files are not the Hugging Face training checkpoint.

```powershell
python training/train.py --model PATH_OR_HUGGING_FACE_MODEL_ID
```

Downloading a model requires network access; transcripts stay local in this implementation. Training uses LoRA and completion-only loss on interviewer targets. It evaluates held-out loss before and after training, saves an adapter, and writes metrics under `training/output`. Long examples fail explicitly instead of silently truncating the target. The spoken-dialogue fine-tune remains unrun because the selected recordings still need verified text and speaker labels; the separate on-screen-question fine-tune has completed.

```powershell
.\.training-venv\Scripts\python.exe training/smoke_test.py
.\.training-venv\Scripts\python.exe training/audit_audio.py
```

Reference: https://huggingface.co/docs/trl/sft_trainer

## Acceptance criteria

- Verified audible interviewer/candidate exchanges from suitable source recordings.
- Training and evaluation split by recording; no guessed or synthetic target labels.
- Successful training and a saved adapter, with before/after held-out metrics.
- Human comparison of base and adapted models on new candidate responses: relevant follow-ups, no invented experience, no repeated questions, and appropriate topic transitions.

Two recordings support an experiment, not a production-quality claim. No model has been trained merely by generating review files or passing preparation tests.
