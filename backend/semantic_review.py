"""Local retrieval of follow-up questions. Similarity is never a correctness score."""
from dataclasses import dataclass
from http.client import HTTPException
import json
import math
import re
import threading
import urllib.request

from backend.practice_cases import RUBRICS

MODEL = "nomic-embed-text:latest"


@dataclass(frozen=True)
class Cue:
    name: str
    example: str
    question: str


# These examples are search keys, not recommended answers. Each follow-up
# explores a specific limit without attributing an action to the candidate.
CUES = {
    "effects": (
        Cue("Request timing", "I debounce the user typing so the search waits before sending requests.",
            "What happens if two searches are already in flight and the first one finishes last?"),
        Cue("Request tracking", "I attach a sequence number to each request and log it for tracing.",
            "When a response arrives, how would you decide whether it can still update the screen?"),
        Cue("Cancellation", "I terminate the previous network call whenever a newer search starts.",
            "How would you test the case where an earlier search finishes just as the next one starts?")),
    "transactions": (
        Cue("Availability check", "I read the available appointments before I save a reservation.",
            "If two customers see the same free slot, what happens when they both try to save?"),
        Cue("Transaction boundary", "I wrap the lookup and the booking insert in a transaction.",
            "At what point could the second transaction discover that the slot was already taken?")),
    "retries": (
        Cue("Timeout handling", "I wait a bit longer and resend the payment when the connection times out.",
            "How would the retry behave if the first payment succeeded but the reply never arrived?"),
        Cue("Client controls", "I disable the checkout button so a customer cannot click twice.",
            "What would protect the order if a different client retried the same operation?")),
    "counts": (Cue("Counting rows", "I count all the rows after joining the two tables.",
                   "For a customer with no orders, what rows reach the count and what should the result be?"),),
    "responsive_images": (Cue("Image sizing", "I set the picture to a specific width in pixels.",
                               "What should the image do when its container becomes narrower than that width?"),),
    "fetch": (
        Cue("Error handling", "I use a try and catch block to handle failures from fetching the data.",
            "How would you tell a missing resource apart from a connection that never reached the server?"),
        Cue("Response handling", "I read the response body and display the returned data.",
            "What would you check before displaying a response body as a successful result?")),
    "state": (Cue("Reading state", "I print the variable right after I update it in the handler.",
                  "How would you compare what the handler sees with what appears on the next render?"),),
    "indexes": (Cue("Index choice", "I would recreate the index or force the planner to use it.",
                    "What evidence would tell you whether using the index is actually cheaper?"),),
    "query_growth": (Cue("Query scaling", "I check how many milliseconds it takes for the page to load.",
                         "What would you measure as the result set grows to isolate database round trips?"),),
    "operation_identity": (Cue("Identical content", "I identify duplicate file uploads by hashing their contents.",
                               "How would you distinguish an intentional second upload from a retry of the first one?"),),
    "delivery": (Cue("Reconnect", "I reconnect to the stream and listen for new events.",
                     "If a live event also arrives during replay, how would the client handle the overlap?"),),
    "coordinates": (Cue("Location test", "I plot a sample marker and make sure it appears on a map.",
                        "What test point would make a swap in the two coordinate values obvious?"),),
    "instant": (Cue("Local clock", "I save the local clock reading as a formatted date string.",
                    "How would another time zone recover the same instant from that value?"),),
    "replay": (Cue("Test replay", "I rerun the random tests several times until the defect appears.",
                   "What could a colleague use to recreate that particular failure on the first attempt?"),),
    "outbox": (Cue("Publish order", "I save the database change first and then notify the message broker.",
                   "How would recovery find a change if the process stopped just before sending the notification?"),),
    "quantiles": (Cue("Combining measurements", "I take the average of the latency percentiles from each server.",
                      "What if one server handled almost all the requests and the others handled only a few?"),),
}


def embed(texts):
    payload = dict(model=MODEL, input=["clustering: " + t for t in texts], keep_alive="10m")
    request = urllib.request.Request("http://127.0.0.1:11434/api/embed", json.dumps(payload).encode(),
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=0.8) as response:
        vectors = json.load(response)["embeddings"]
    if not isinstance(vectors, list) or len(vectors) != len(texts):
        raise ValueError("Incomplete embedding response")
    for v in vectors:
        if (not isinstance(v, list) or len(v) != 768 or not all(type(x) in (float, int) for x in v)
                or not 0.99 < math.hypot(*v) < 1.01):
            raise ValueError("Invalid embedding")
    return vectors


class ReferenceSearch:
    """One small, per-server vector index. Only fixed reference vectors are cached."""
    def __init__(self, encode=embed):
        self.encode = encode
        self.lock = threading.Lock()
        self.cache = {}

    @staticmethod
    def references(key):
        return [cue.example for cue in CUES[key]] + [RUBRICS[key].rationale,
                "I don't know. I would ask a colleague and look at the documentation."]

    def warm(self, key):
        """Prepare static reference vectors during playback, without candidate data."""
        if key not in CUES or key in self.cache or not self.lock.acquire(blocking=False):
            return

        def run():
            try:
                self.cache[key] = self.encode(self.references(key))
            except (OSError, HTTPException, ValueError, TypeError, KeyError, OverflowError):
                pass  # A cold model can exceed the time limit. Retry on demand.
            finally:
                self.lock.release()
        threading.Thread(target=run, name="reference-preparation", daemon=True).start()

    def find(self, key, answer):
        if key not in CUES or not self.lock.acquire(blocking=False):
            return None
        try:
            # Long answers and compound claims need human review. Never return
            # inferred words as evidence or retain candidate vectors.
            parts = [s for s in re.split(r"(?<=[.!?])\s+", answer.strip()) if 4 <= len(s.split()) and len(s) <= 240]
            if not parts or len(parts) > 4:
                return None
            cues = CUES[key]
            vectors = self.encode(parts + ([] if key in self.cache else self.references(key)))
            if key not in self.cache:
                self.cache[key] = vectors[len(parts):]
            matches = []
            for sentence, vector in zip(parts, vectors):
                scores = [math.sumprod(vector, other) for other in self.cache[key]]
                rank = sorted(range(len(scores)), key=scores.__getitem__, reverse=True)
                best = rank[0]
                if best < len(cues) and scores[best] >= .69 and scores[best] - scores[rank[1]] >= .045:
                    matches.append((scores[best], cues[best], sentence))
            if matches:
                _, cue, quote = max(matches, key=lambda item: item[0])
                return cue, quote
        except (OSError, HTTPException, ValueError, TypeError, KeyError, OverflowError):
            return None
        finally:
            self.lock.release()
