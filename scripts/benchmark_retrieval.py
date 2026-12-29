"""Reproducible local smoke test. Synthetic answers and provisional labels only."""
from collections import Counter
import time

from backend import practice_cases
from backend.interview_controller import plan_turn
from backend.live_interviewer import create_session
from backend.semantic_review import ReferenceSearch

# Expected follow-up topic, or None for a control. Keep these samples out of
# the search index. A miss leaves the original guided question in place.
SAMPLES = (
    ('effects', 'I would put a timer after the last keystroke before firing off the search.', 'Request timing'),
    ('effects', 'Each request gets its own number which I write to the application log.', 'Request tracking'),
    ('transactions', 'I would see if anyone had booked the appointment and save it if it was available.', 'Availability check'),
    ('retries', 'As soon as someone presses pay I lock the button until the operation completes.', 'Client controls'),
    ('retries', 'Once the request has expired I try sending the charge a second time.', 'Timeout handling'),
    ('fetch', 'I would wrap the call in an exception handler to display the error.', 'Error handling'),
    ('responsive_images', 'I would give the photograph a width of four hundred pixels.', 'Image sizing'),
    ('indexes', 'I would remove that index and recreate it from scratch.', 'Index choice'),
    ('query_growth', 'I measure the time from clicking a link until the screen finishes loading.', 'Query scaling'),
    ('outbox', 'After the commit finishes I post the event to the queue.', 'Publish order'),
    ('effects', 'I compared the estimates with the release schedule.',None),
    ('fetch', 'This was a training application with a large team.',None),
    ('retries', 'I would investigate the deployment logs with my team.',None),
    ('transactions', 'I would ask for a design review before proceeding.',None),
    ('effects', 'I discard obsolete results before rendering the screen.',None),
    ('retries', 'For a retry I reuse the same idempotency key.',None)
)


def benchmark():
    search = ReferenceSearch()
    session = create_session(dict(role="Full-Stack Developer", experience="3",
                                  target_level="senior", question_limit=8,
                                  resume="I work on an application.",
                                  job_description="Develop user interfaces and services.",
                                  question_mode="model"))
    cases = {case.concept: case for case in practice_cases.CASES}
    totals = Counter()
    for key, answer, expected in SAMPLES:
        case = cases[key]
        # Inject the review question directly to isolate retrieval from generation.
        session["messages"][-1].update(content=case.question("mid"), knowledge=case.reference("mid"))
        before, _ = plan_turn(session, answer)
        start = time.monotonic()
        actual, question = plan_turn(session, answer, search=search)
        elapsed = time.monotonic() - start
        if (before["signal"], before["action"]) != (actual["signal"], actual["action"]):
            raise RuntimeError("Retrieval changed the assessment or decision")
        cue = actual.get("retrieved_cue")
        if cue and (actual["quote"] not in answer or question["generation_method"] != "semantic_follow_up"):
            raise RuntimeError("Missing evidence or inconsistent question source")
        if expected is None:
            outcome = "extra match" if cue else "control"
        else:
            outcome = "matched" if cue == expected else "wrong topic" if cue else "guided"
        totals[outcome] += 1
        print(f"{key:18} {outcome:12} {elapsed:.2f}s   {cue or '-'}")
    return dict(totals)


if __name__ == "__main__":
    print(benchmark())
