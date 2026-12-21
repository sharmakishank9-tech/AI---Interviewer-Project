# Which model should Cadence pilot?

**Cadence · Full-Stack Developer · 19 December 2026**

<b>Pilot Qwen3.5-9B on a GPU for concurrent Full-Stack Developer interviews.</b> Keep guided questions live on the current PC. Try Qwen3.5-4B first on existing hardware and use it as the cost baseline for the 9B comparison.

### What happened on the current PC

Six of six model requests timed out. Cadence recovered every turn with the same question as guided mode. Switching between the two installed models gave candidates no additional value in these cases.

| Current option | Model file | Median time | What the candidate received |
| --- | --- | --- | --- |
| Quick guided | None | 1.04 ms | Three immediate prompts. Two used the same generic trade-off question for Java and React. |
| Phi-3 Mini | 2.18 GB | 6.012 s | Three guided fallbacks after three timeouts. |
| Mistral 7B | 4.37 GB | 6.016 s | Three guided fallbacks after three timeouts. |

Local test at revision c7159a6 on a four-core i5-8350U, about 16 GB RAM, integrated graphics and Ollama 0.40.22. Three synthetic cases per option, one fresh session per case. Timings cover question selection only. Sequential calls may include startup or queue delays. The six-second socket timeout prevents a comparison of completed model answers.

### Shortlist for the next test

| Candidate | IFEval | LiveCodeBench v6 | Ollama size | Why test it |
| --- | --- | --- | --- | --- |
| Qwen3.5-4B | 89.8 | 55.8 | 3.3-4.0 GB | Smaller local trial. Test the speed and quality trade-off first. |
| Qwen3.5-9B | 91.5 | 65.6 | 6.6-7.6 GB | Best instruction score here. Stronger coding score than 4B. |
| GPT-OSS-20B | 88.2 | 74.6 | 14 GB | Best coding score here. Reserve for deeper technical comparisons on a GPU. |

Qwen reports these instruction-following and coding scores in one comparison. Neither benchmark measures interviewing accuracy. Ollama download sizes vary by build and exclude runtime memory. These three Apache 2.0 candidates were not installed or timed for this review.

### Why 9B leads the shortlist

Cadence needs one relevant question tied to the job description and the answer. Following those constraints takes priority over writing a complete solution. The 9B model offers a 9.8-point coding gain over 4B at roughly twice the download size. Select 4B if the larger model fails to improve human-rated interviews at the agreed latency and cost.

**Scores and licenses**  [Qwen comparison](https://huggingface.co/Qwen/Qwen3.5-4B/raw/main/README.md) · [Qwen 4B](https://huggingface.co/Qwen/Qwen3.5-4B) · [Qwen 9B](https://huggingface.co/Qwen/Qwen3.5-9B) · [OpenAI 20B](https://huggingface.co/openai/gpt-oss-20b)

**Model sizes**  [Ollama Qwen tags](https://ollama.com/library/qwen3.5/tags) · [Ollama GPT-OSS](https://ollama.com/library/gpt-oss:20b)

## What a good interview should test

Three employer postings informed the synthetic cases. They cover different stacks and seniority levels. Use them to design test scenarios. They cannot establish market-wide skill frequencies.

| Role source | Competency to probe | Example question for the next trial |
| --- | --- | --- |
| Capco | React, accessibility, Java APIs and authentication | If a session expires while someone is editing a form, how would you preserve their work safely? |
| Factored | React, Python APIs, PostgreSQL and monitoring | A dashboard slows down after release. What would you measure first to locate the delay? |
| Ashley Digital | Node.js, events, retries and order consistency | A customer retries checkout after a timeout. How would you prevent a duplicate order? |

<b>Where to improve.</b> The guided rules selected the expected follow-up in six simple checks for ownership and verification. But after a candidate described testing an expired session, Cadence asked a generic Java question. A stronger follow-up would ask how to verify that an unsaved form survives reauthentication. Keep behavioral and HR questions in the plan.

### Technical plan

<b>1   Separate the decision from the wording.</b> Keep topic selection, follow-up limits and source checks in Python. Give the model a short evidence packet and request one JSON question. Verify thinking controls in Ollama and test direct answers. Record why each fallback happened.

<b>2   Measure capacity before adding GPUs.</b> Cadence has one generation slot. At 100 concurrent interviews and one answer every 45 seconds, plan for 2.22 turns per second on average. Test bursts with speech enabled. Separate speech workers from model serving. Pilot vLLM with JSON constraints, bounded queues and replicas if demand warrants it.

<b>3   Compare cost per completed interview.</b> Local tests avoid metered API fees. As a future budget example, Lambda lists one A6000 at $1.09 per hour. At 730 hours and 10,000 completed interviews, one instance costs $795.70 or about $0.08 each. This assumes sufficient capacity and excludes speech, storage, operations and tax.

### Proposed release criteria

Reserve 30 unseen job descriptions and 120 varied answers. Include vague, detailed, contradictory and no-experience replies. Have two engineers label when to probe or move on, resolve disagreements and review randomized questions without model names.

<b>Quality.</b> Require at least 90% correct follow-up decisions and zero unsupported candidate claims in the sample. Prefer 9B only if its share of technically sound, job-specific questions beats 4B by at least five percentage points at an acceptable cost.

<b>Speed and reliability.</b> Test 1, 10 and 100 concurrent sessions. At 100, target fewer than 5% fallbacks on eligible requests and a 95th percentile below five seconds from last word to next audio. Measure cold starts separately. Keep guided mode live until a model passes.

**Role postings**  [Capco](https://job-boards.greenhouse.io/capco/jobs/8414310) · [Factored](https://job-boards.greenhouse.io/factored/jobs/4502977008) · [Ashley Digital](https://job-boards.greenhouse.io/ashleydigital/jobs/6184840004)

**Engineering**  [Ollama JSON](https://docs.ollama.com/capabilities/structured-outputs) · [Thinking controls](https://docs.ollama.com/capabilities/thinking) · [vLLM JSON](https://docs.vllm.ai/en/stable/features/structured_outputs/) · [Replicas](https://docs.vllm.ai/en/stable/serving/data_parallel_deployment/) · [Lambda pricing](https://lambda.ai/instances)

### Reproduce the pilot

Run `python -m scripts.benchmark_full_stack` from the repository root in the project environment with local Ollama and both baseline models installed. Per-case data is written to `reports/full_stack_results.json` and `reports/full_stack_controls.json`. Each case starts an eight-question plan and measures only the second question. No candidate data is used.
