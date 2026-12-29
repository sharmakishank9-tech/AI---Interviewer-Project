"""Synthetic diagnostic set. No answer labels, candidate data or private records go to Ollama."""
import argparse
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.request import Request, urlopen

from backend.live_interviewer import Store, OLLAMA
from scripts.benchmark_intelligence import route

# Each set includes a minimal sound explanation, a misconception and an incomplete reply.
TOPICS = [
    ("fetch", "How would you handle HTTP 404 when using the native browser fetch API?",
     "I check response.ok and handle a false value separately from network failures.",
     "The promise rejects on a 404 so my catch block covers that.",
     "There is a catch block around the request."),
    ("state", "In React, what does reading state just after calling its setter in one event handler give you?",
     "That handler sees the previous value. The update is visible on the next render.",
     "The variable changes immediately in this handler.",
     "React manages updates for the component."),
    ("effects", "In React useEffect, how do you prevent a stale search response replacing newer results?",
     "I ignore stale responses using a request ID and discard results that no longer match.",
     "Responses arrive in order so the most recent query wins.",
     "Debouncing the input reduces the traffic."),
    ("transactions", "In PostgreSQL at Read Committed, how do you prevent two confirmed bookings for the same slot?",
     "A unique constraint on the non-null slot ID rejects the second insert. I handle the conflict.",
     "Putting the lookup and insert inside a transaction is enough.",
     "I read the schedule before creating a reservation."),
    ("indexes", "Why might PostgreSQL choose a sequential scan when an index exists?",
     "For a small table a sequential scan may cost less than fetching rows through an index.",
     "A sequential scan means the index is broken.",
     "I usually start by opening the query plan."),
    ("retries", "After a timeout, how would you safely retry a POST that creates an order?",
     "Reuse the same idempotency key. The server deduplicates requests and returns the original result.",
     "A timeout means nothing was saved so I just resend it.",
     "I would use exponential backoff with jitter."),
]


def decide(model, question, answer, *, reference=None):
    evidence = dict(question=question, answer=answer)
    if reference:
        evidence["reference_principle"] = reference
    payload = dict(model=model, stream=False, keep_alive="2m",
                   options=dict(temperature=0, num_predict=32, num_ctx=1024),
                   messages=[dict(role="system", content=(
                       "You are a full stack interviewer. Select next for a technically sound answer, "
                       "follow_up for a wrong or incomplete answer. Evaluate meaning, not length.")),
                       dict(role="user", content=json.dumps(evidence))],
                   format=dict(type="object", required=["decision"], properties=dict(
                       decision=dict(type="string", enum=["next", "follow_up"]))))
    if model.startswith("qwen3"):
        payload["think"] = False
    req = Request(OLLAMA + "/api/chat", json.dumps(payload).encode(), {"Content-Type": "application/json"})
    with urlopen(req, timeout=90) as response:
        return json.loads(json.load(response)["message"]["content"])["decision"]


def run(model, topics=TOPICS):
    rows = []
    with TemporaryDirectory() as tmp:
        store = Store(Path(tmp) / "synthetic.db")
        for topic, question, *answers in topics:
            for index, answer in enumerate(answers):
                key = f"{topic}-{index}"
                start = perf_counter()
                try:
                    if model == "guided":
                        result = route(store, dict(case_id=key, question=question, answer=answer,
                            level="senior", resume="I maintained a web application.",
                            job_description="Build React interfaces and APIs. Optimize PostgreSQL queries."))
                        action = result["actual"]
                    else:
                        action = decide(model, question, answer)
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    action = type(exc).__name__
                row = dict(case=key, action=action, expected="follow_up" if index else "next",
                           seconds=round(perf_counter()-start, 3))
                rows.append(row)
                print(model, key, action, row["seconds"], flush=True)
    print(json.dumps(dict(model=model, matches=sum(r["action"] == r["expected"] for r in rows),
                          cases=len(rows), median=median(r["seconds"] for r in rows),
                          within_six=sum(r["seconds"] <= 6 and r["action"] in ("next", "follow_up") for r in rows),
                          misses=[r["case"] for r in rows if r["action"] != r["expected"]])))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model", nargs="?", choices=["guided", "phi3:mini", "qwen3:0.6b", "mistral:latest"], default="guided")
    run(parser.parse_args().model)
