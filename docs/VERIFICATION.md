# Verify Cadence locally

Run commands in PowerShell from the project root after [setup](../README.md#start). The [app report](../output/pdf/Cadence_App_Report.pdf) contains the dated results. Rerunning checks uses the current code and can produce different results.

## Guided and voice checks

```powershell
$python = ".\.app-venv\Scripts\python.exe"
& $python -B -m unittest discover -s tests -q
node --test tests/voice_frontend.test.cjs
& $python -B -m scripts.benchmark_generalization
& $python -B -m scripts.benchmark_intelligence
& $python -B -m scripts.audit_guided
& $python -B -m scripts.audit_memory
```

The role check uses the [role list](../tests/fixtures/interview_roles.psv), a sparse résumé and repeated answers. It checks script variation, category order and job references. The Full-Stack benchmark substitutes a fixed question in a temporary interview. It checks the next action with one probe slot available. Keep the versioned inputs and baselines in `tests/fixtures/` unchanged.

Audits recreate local traces in `reports/`. Keep the deployment directory, demo files and review forms private. A bulk cleanup of that directory would also affect tester access and saved pilot data.

## Memory check

Use guided mode with Full-Stack Developer, three relevant years, Senior and 12 questions. Set the résumé to “I maintain web applications.” Use “Build React interfaces and SQL reports. Monitor checkout latency.” for the job description.

Use “I prefer to explain with a concrete example.” except at Q2 and Q7. Say “I reduced checkout latency by 40%.” at Q2 and “I reduced checkout latency by 15%.” at Q7. Look for a neutral question about measurement conditions at Q8. Inspect **Earlier and later statements** in the review. With eight questions the final HR slot takes priority.

## Independent reviewers

Give each engineer only their own shuffled CSV and the corresponding guide. Withhold results, provisional labels, the main report and the other person's decisions until both have finished.

| Folder under `reports/` | Forms | Instructions |
| --- | --- | --- |
| `full_stack_v1/` | 120 cases per reviewer | [Full-Stack guide](FULL_STACK_REVIEWER.md) |
| `guided_paraphrases/` | 32 cases per reviewer | [Full-Stack guide](FULL_STACK_REVIEWER.md) |
| `memory/` | 16 cases per reviewer | [Memory guide](MEMORY_REVIEWER.md) |

Generate missing v1 forms with the first command. Run the scoring command only after both engineers have completed their own files.

```powershell
& $python -B -m scripts.benchmark_intelligence --forms
$dir = "reports/full_stack_v1"
& $python -B -m scripts.benchmark_intelligence --reviews "$dir/review_A.csv" "$dir/review_B.csv"
```

If the decisions differ, resolve each item together and fill in the decision and reason in `disagreements.csv`. Repeat the scoring command with `--resolution "$dir/disagreements.csv"`. Use a fresh `--out` folder for another review cycle. The v1 scoring command applies only to the v1 forms.

The guided and memory audits create missing forms without overwriting existing ones. Compare paraphrase decisions by case ID. Rerun the memory audit after completing both memory forms to check agreement. Record reviewer sign-off separately.

## Optional model and speech checks

The model comparisons require Ollama and the corresponding installed weights. Speech checks require the local speech setup. The browser check uses Playwright, Chrome and simulated microphone input. Validate physical devices separately using the [voice guide](HANDS_FREE_VOICE.md).

```powershell
& $python -B -m scripts.benchmark_reasoning
& $python -B -m scripts.benchmark_reasoning phi3:mini
& $python -B -m scripts.benchmark_reasoning mistral:latest
& $python -B -m scripts.benchmark_reasoning qwen3:0.6b
& $python -B -m scripts.benchmark_qwen --dataset balanced
& $python -B -m scripts.benchmark_qwen
& $python -B -m scripts.benchmark_full_stack
& $python -B -m scripts.benchmark_transfer
& $python -B -m scripts.benchmark_voice_turn
node scripts/check_voice_browser.cjs
```

Qwen runs write JSON to `reports/qwen/`. Set `$env:CADENCE_VOICE_SCREENSHOTS = "1"` before the browser check to save previews in `reports/voice_checks/`. Demo sessions live in `reports/demo/` and the recorded walkthrough lives in `reports/agent_k_demo/`.

The four-answer reviewer trial used the separate [local reference checker](../backend/second_read.py). The reasoning benchmark measures next actions. Keep those two evaluations separate.
